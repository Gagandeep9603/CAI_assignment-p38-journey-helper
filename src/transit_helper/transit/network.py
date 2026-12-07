"""Loads the synthetic transit network and answers basic timetable questions.

Timetables are generated from service patterns (first departure, last departure,
headway) so that every departure is deterministic and explainable.
"""
from __future__ import annotations

import difflib
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path


def hhmm_to_min(value: str) -> int:
    h, m = value.split(":")
    return int(h) * 60 + int(m)


def min_to_hhmm(value: int) -> str:
    return f"{value // 60:02d}:{value % 60:02d}"


def day_type_for(d: date) -> str:
    wd = d.weekday()
    if wd == 5:
        return "saturday"
    if wd == 6:
        return "sunday"
    return "weekday"


@dataclass(frozen=True)
class Stop:
    id: str
    name: str
    aliases: tuple
    step_free: bool


@dataclass
class Line:
    id: str
    name: str
    mode: str
    aliases: tuple
    stop_ids: list            # ordered stop ids
    offsets: list             # cumulative minutes from the first stop
    service: dict             # day_type -> {first, last, headway}
    index: dict = field(default_factory=dict)  # stop_id -> position

    def __post_init__(self):
        self.index = {sid: i for i, sid in enumerate(self.stop_ids)}

    @property
    def total_minutes(self) -> int:
        return self.offsets[-1]

    def direction(self, board: str, alight: str) -> int:
        """+1 = towards the last stop, -1 = towards the first stop."""
        return 1 if self.index[board] < self.index[alight] else -1

    def terminal_name_id(self, direction: int) -> str:
        return self.stop_ids[-1] if direction == 1 else self.stop_ids[0]

    def offset_from_origin(self, stop_id: str, direction: int) -> int:
        """Minutes from the terminal where the trip starts to stop_id."""
        i = self.index[stop_id]
        return self.offsets[i] if direction == 1 else self.total_minutes - self.offsets[i]

    def ride_minutes(self, board: str, alight: str) -> int:
        return abs(self.offsets[self.index[alight]] - self.offsets[self.index[board]])

    def stops_between(self, board: str, alight: str) -> int:
        return abs(self.index[alight] - self.index[board])

    def departures_at(self, stop_id: str, direction: int, day_type: str) -> list[int]:
        """All departure minutes (since midnight) from stop_id in a direction."""
        pattern = self.service.get(day_type)
        if not pattern:
            return []
        first, last, headway = hhmm_to_min(pattern["first"]), hhmm_to_min(pattern["last"]), pattern["headway"]
        off = self.offset_from_origin(stop_id, direction)
        return [t + off for t in range(first, last + 1, headway)]

    def next_departure(self, stop_id: str, direction: int, day_type: str, not_before: int) -> int | None:
        for t in self.departures_at(stop_id, direction, day_type):
            if t >= not_before:
                return t
        return None


class TransitNetwork:
    def __init__(self, path: Path):
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        self.city = raw["city"]
        self.notice = raw["notice"]
        self.transfer_buffer = int(raw.get("transfer_buffer_min", 4))
        self.fares = raw["fares"]
        self.stops: dict[str, Stop] = {
            s["id"]: Stop(s["id"], s["name"], tuple(a.lower() for a in s["aliases"]), bool(s["step_free"]))
            for s in raw["stops"]
        }
        self.lines: dict[str, Line] = {}
        for ln in raw["lines"]:
            self.lines[ln["id"]] = Line(
                id=ln["id"], name=ln["name"], mode=ln["mode"],
                aliases=tuple(a.lower() for a in ln.get("aliases", [])),
                stop_ids=[s for s, _ in ln["stops"]], offsets=[o for _, o in ln["stops"]],
                service=ln["service"],
            )
        self._validate()
        # alias -> stop_id lookup (stop names are aliases too)
        self.alias_index: dict[str, str] = {}
        for stop in self.stops.values():
            self.alias_index[stop.name.lower()] = stop.id
            for alias in stop.aliases:
                self.alias_index[alias] = stop.id
        self.line_alias_index: dict[str, str] = {}
        for line in self.lines.values():
            self.line_alias_index[line.id.lower()] = line.id
            self.line_alias_index[line.name.lower()] = line.id
            for alias in line.aliases:
                self.line_alias_index[alias] = line.id

    def _validate(self) -> None:
        for line in self.lines.values():
            for sid in line.stop_ids:
                if sid not in self.stops:
                    raise ValueError(f"Line {line.id} references unknown stop {sid}")
            if line.offsets != sorted(line.offsets):
                raise ValueError(f"Line {line.id} offsets must increase")

    def lines_at(self, stop_id: str) -> list[Line]:
        return [ln for ln in self.lines.values() if stop_id in ln.index]

    def stop_name(self, stop_id: str) -> str:
        return self.stops[stop_id].name

    def fare(self, mode: str, n_stops: int) -> int:
        rule = self.fares[mode]
        return min(rule["max"], rule["base"] + rule["per_stop"] * n_stops)

    def first_service(self, stop_id: str, day_type: str) -> int | None:
        times = []
        for line in self.lines_at(stop_id):
            for direction in (1, -1):
                if line.index[stop_id] == (len(line.stop_ids) - 1 if direction == 1 else 0):
                    continue  # no departures towards the end you are already at
                deps = line.departures_at(stop_id, direction, day_type)
                if deps:
                    times.append(deps[0])
        return min(times) if times else None

    def resolve_stop(self, query: str) -> dict:
        """Exact alias match, then fuzzy match. Returns a status dictionary."""
        q = " ".join(query.lower().replace("-", " ").split())
        if not q:
            return {"status": "not_found", "query": query, "candidates": []}
        if q in self.alias_index:
            sid = self.alias_index[q]
            return {"status": "exact", "query": query, "stop_id": sid, "name": self.stop_name(sid)}
        # stop names that contain the query as a word, e.g. "park" -> Tech Park, Green Park
        contains = sorted({sid for alias, sid in self.alias_index.items()
                           if len(q) >= 3 and q in alias.split()})
        if len(contains) == 1:
            sid = contains[0]
            return {"status": "fuzzy", "query": query, "stop_id": sid, "name": self.stop_name(sid)}
        if len(contains) > 1:
            return {"status": "ambiguous", "query": query,
                    "candidates": [{"stop_id": s, "name": self.stop_name(s)} for s in contains]}
        close = difflib.get_close_matches(q, list(self.alias_index), n=3, cutoff=0.75)
        ids = list(dict.fromkeys(self.alias_index[c] for c in close))
        if len(ids) == 1 or (ids and difflib.SequenceMatcher(None, q, close[0]).ratio() >= 0.85):
            sid = ids[0]
            return {"status": "fuzzy", "query": query, "stop_id": sid, "name": self.stop_name(sid)}
        suggestions = difflib.get_close_matches(q, list(self.alias_index), n=3, cutoff=0.45)
        sugg_ids = list(dict.fromkeys(self.alias_index[c] for c in suggestions))
        return {"status": "not_found", "query": query,
                "candidates": [{"stop_id": s, "name": self.stop_name(s)} for s in sugg_ids]}
