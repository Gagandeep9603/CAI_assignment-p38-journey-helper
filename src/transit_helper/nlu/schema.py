"""The single NLU contract shared by the Gemini and rule-based engines.

Whatever produced it, an NLU result is validated here before the dialogue
policy sees it: unknown keys are dropped, enums are enforced and values are
normalised. This is the main guard against malformed LLM output.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from . import timeparse

INTENTS = (
    "plan_trip", "modify_trip", "next_departures", "select_option", "provide_info",
    "save_place", "set_preference", "recall_memory", "forget_memory", "repeat_last_trip",
    "greeting", "help", "reset", "goodbye", "out_of_scope", "unknown",
)
PLACE_LABELS = ("home", "work", "college")
PREFERENCES = ("fastest", "fewest_transfers", "cheapest")
MODES = ("metro", "bus")
FORGET_TARGETS = PLACE_LABELS + ("preferences", "all")


@dataclass
class NLUResult:
    intent: str = "unknown"
    origin: str | None = None
    destination: str | None = None
    place: str | None = None            # a place with no clear role (answer to a question)
    stop: str | None = None             # stop for next_departures
    line: str | None = None
    time: str | None = None             # HH:MM
    time_type: str | None = None        # depart | arrive
    date: str | None = None             # today/tomorrow/<weekday>/next <weekday>/YYYY-MM-DD
    preference: str | None = None
    modes: list | None = None
    accessible: bool | None = None
    option_index: int | None = None
    place_label: str | None = None
    place_stop: str | None = None
    forget_target: str | None = None
    more: bool = False
    standing: bool = False              # preference should be remembered long-term
    source: str = "rules"               # gemini | rules | rules_fallback
    notes: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v not in (None, [], False) or k == "intent"}


def _clean_text(value, limit=60):
    if not isinstance(value, str):
        return None
    value = " ".join(value.split()).strip(" .,!?")
    return value[:limit] if value else None


def _label(value):
    v = _clean_text(value)
    if not v:
        return None
    v = v.lower()
    v = "work" if v in ("office", "workplace") else v
    return v if v in PLACE_LABELS else None


def validate_nlu(data: dict, source: str) -> NLUResult:
    """Coerce an untrusted dict into a valid NLUResult (raises ValueError if hopeless)."""
    if not isinstance(data, dict):
        raise ValueError("NLU output is not an object")
    intent = data.get("intent")
    if intent not in INTENTS:
        raise ValueError(f"invalid intent {intent!r}")
    r = NLUResult(intent=intent, source=source)
    for key in ("origin", "destination", "place", "stop", "line", "place_stop"):
        setattr(r, key, _clean_text(data.get(key)))
    r.place_label = _label(data.get("place_label"))
    ft = _clean_text(data.get("forget_target"))
    if ft:
        ft = ft.lower()
        ft = "all" if ft == "everything" else ("work" if ft == "office" else ft)
        r.forget_target = ft if ft in FORGET_TARGETS else None
    t = data.get("time")
    if t is not None:
        r.time = timeparse.normalise_time(str(t))
    tt = data.get("time_type")
    r.time_type = tt if tt in ("depart", "arrive") else None
    d = data.get("date")
    if d is not None:
        r.date = timeparse.normalise_date_keyword(str(d))
    p = data.get("preference")
    r.preference = p if p in PREFERENCES else None
    m = data.get("modes")
    if isinstance(m, list):
        mm = [x for x in m if x in MODES]
        r.modes = sorted(set(mm)) or None
    a = data.get("accessible")
    r.accessible = a if isinstance(a, bool) else None
    oi = data.get("option_index")
    if isinstance(oi, int) and not isinstance(oi, bool) and 1 <= oi <= 5:
        r.option_index = oi
    r.more = bool(data.get("more")) if isinstance(data.get("more"), bool) else False
    r.standing = bool(data.get("standing")) if isinstance(data.get("standing"), bool) else False
    return r
