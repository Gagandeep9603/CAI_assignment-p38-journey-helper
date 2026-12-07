"""Validated tool registry (L4: tools / function calling).

Every tool is registered with a JSON-style parameter schema. The dialogue
policy (or the LLM, via the NLU layer) can only *propose* a call; the registry
validates the name and arguments against the allow-list before execution,
times the call and converts any exception into a structured error result.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from datetime import date

from .network import TransitNetwork, day_type_for, hhmm_to_min, min_to_hhmm
from .planner import MODES, PREFERENCES, JourneyPlanner

HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class ToolArgumentError(ValueError):
    pass


@dataclass
class ToolResult:
    tool: str
    args: dict
    ok: bool
    data: dict = field(default_factory=dict)
    error: str | None = None
    latency_ms: float = 0.0

    def to_log(self) -> dict:
        summary = dict(self.data)
        if "options" in summary:
            summary["options"] = [
                {"depart": o["depart"], "arrive": o["arrive"], "transfers": o["transfers"],
                 "lines": [leg["line_id"] for leg in o["legs"]]} for o in summary["options"]]
        return {"tool": self.tool, "args": self.args, "ok": self.ok, "error": self.error,
                "latency_ms": round(self.latency_ms, 2), "result": summary}


@dataclass
class ToolSpec:
    name: str
    description: str
    params: dict          # name -> {"type": ..., "required": bool, "enum": [...]}
    func: callable


class ToolRegistry:
    def __init__(self, network: TransitNetwork):
        self.net = network
        self.planner = JourneyPlanner(network)
        self._tools: dict[str, ToolSpec] = {}
        self._register_defaults()

    # ---------------- registration ----------------
    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def specs(self) -> list[dict]:
        """Tool descriptions (used in documentation and the LLM prompt)."""
        return [{"name": s.name, "description": s.description, "parameters": s.params}
                for s in self._tools.values()]

    def _register_defaults(self) -> None:
        self.register(ToolSpec(
            "resolve_stop", "Match a free-text place name to a known stop id.",
            {"query": {"type": "str", "required": True}}, self._resolve_stop))
        self.register(ToolSpec(
            "plan_journey", "Plan a journey between two stop ids on a date and time.",
            {"origin_id": {"type": "stop_id", "required": True},
             "destination_id": {"type": "stop_id", "required": True},
             "date": {"type": "iso_date", "required": True},
             "time": {"type": "hhmm", "required": True},
             "time_type": {"type": "str", "required": True, "enum": ["depart", "arrive"]},
             "preference": {"type": "str", "required": True, "enum": list(PREFERENCES)},
             "modes": {"type": "list", "required": True, "enum": list(MODES)},
             "accessible": {"type": "bool", "required": True}},
            self._plan_journey))
        self.register(ToolSpec(
            "next_departures", "List the next departures from a stop.",
            {"stop_id": {"type": "stop_id", "required": True},
             "date": {"type": "iso_date", "required": True},
             "time": {"type": "hhmm", "required": True},
             "line_id": {"type": "line_id", "required": False},
             "mode": {"type": "str", "required": False, "enum": list(MODES)},
             "count": {"type": "int", "required": False}},
            self._next_departures))

    # ---------------- validation + execution ----------------
    def validate(self, name: str, args: dict) -> dict:
        if name not in self._tools:
            raise ToolArgumentError(f"Tool '{name}' is not in the allow-list")
        spec = self._tools[name]
        unknown = set(args) - set(spec.params)
        if unknown:
            raise ToolArgumentError(f"Unexpected arguments for {name}: {sorted(unknown)}")
        clean = {}
        for pname, rule in spec.params.items():
            value = args.get(pname)
            if value is None:
                if rule.get("required"):
                    raise ToolArgumentError(f"Missing required argument '{pname}' for {name}")
                continue
            clean[pname] = self._check_type(pname, value, rule)
        return clean

    def _check_type(self, pname: str, value, rule: dict):
        kind = rule["type"]
        if kind == "str":
            if not isinstance(value, str) or not value.strip() or len(value) > 120:
                raise ToolArgumentError(f"'{pname}' must be a non-empty string")
        elif kind == "stop_id":
            if value not in self.net.stops:
                raise ToolArgumentError(f"Unknown stop id '{value}'")
        elif kind == "line_id":
            if value not in self.net.lines:
                raise ToolArgumentError(f"Unknown line id '{value}'")
        elif kind == "iso_date":
            try:
                date.fromisoformat(value)
            except (TypeError, ValueError):
                raise ToolArgumentError(f"'{pname}' must be YYYY-MM-DD")
        elif kind == "hhmm":
            if not isinstance(value, str) or not HHMM.match(value):
                raise ToolArgumentError(f"'{pname}' must be HH:MM (24h)")
        elif kind == "bool":
            if not isinstance(value, bool):
                raise ToolArgumentError(f"'{pname}' must be true/false")
        elif kind == "int":
            if not isinstance(value, int) or not 1 <= value <= 10:
                raise ToolArgumentError(f"'{pname}' must be an integer 1-10")
        elif kind == "list":
            if not isinstance(value, list) or not value:
                raise ToolArgumentError(f"'{pname}' must be a non-empty list")
        if "enum" in rule:
            items = value if isinstance(value, list) else [value]
            bad = [v for v in items if v not in rule["enum"]]
            if bad:
                raise ToolArgumentError(f"'{pname}' has invalid value(s) {bad}")
        return value

    def call(self, name: str, args: dict) -> ToolResult:
        start = time.perf_counter()
        try:
            clean = self.validate(name, args)
            data = self._tools[name].func(**clean)
            return ToolResult(name, clean, True, data, None, (time.perf_counter() - start) * 1000)
        except ToolArgumentError as exc:
            return ToolResult(name, args, False, {}, f"invalid_arguments: {exc}",
                              (time.perf_counter() - start) * 1000)
        except Exception as exc:  # tool crashed: never crash the conversation
            return ToolResult(name, args, False, {}, f"tool_failure: {type(exc).__name__}: {exc}",
                              (time.perf_counter() - start) * 1000)

    # ---------------- tool implementations ----------------
    def _resolve_stop(self, query: str) -> dict:
        return self.net.resolve_stop(query)

    def _plan_journey(self, origin_id, destination_id, date, time, time_type,
                      preference, modes, accessible) -> dict:
        from datetime import date as _date
        day_type = day_type_for(_date.fromisoformat(date))
        result = self.planner.plan(origin_id, destination_id, day_type, hhmm_to_min(time),
                                   time_type, preference, modes, accessible)
        result["day_type"] = day_type
        return result

    def _next_departures(self, stop_id, date, time, line_id=None, mode=None, count=3) -> dict:
        from datetime import date as _date
        day_type = day_type_for(_date.fromisoformat(date))
        t0 = hhmm_to_min(time)
        rows = []
        for line in self.net.lines_at(stop_id):
            if line_id and line.id != line_id:
                continue
            if mode and line.mode != mode:
                continue
            for direction in (1, -1):
                end_index = len(line.stop_ids) - 1 if direction == 1 else 0
                if line.index[stop_id] == end_index:
                    continue
                towards = self.net.stop_name(line.terminal_name_id(direction))
                for dep in line.departures_at(stop_id, direction, day_type):
                    if dep >= t0:
                        rows.append({"line_id": line.id, "line_name": line.name, "mode": line.mode,
                                     "towards": towards, "time": min_to_hhmm(dep), "_min": dep})
        rows.sort(key=lambda r: (r["_min"], r["line_id"]))
        rows = rows[:count]
        for r in rows:
            r.pop("_min")
        status = "ok" if rows else "no_departures"
        out = {"status": status, "stop_id": stop_id, "stop_name": self.net.stop_name(stop_id),
               "day_type": day_type, "departures": rows}
        if not rows:
            first = self.net.first_service(stop_id, day_type)
            out["first_service_today"] = min_to_hhmm(first) if first is not None else None
        return out
