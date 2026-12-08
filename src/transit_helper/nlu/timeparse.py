"""Time and date expression parsing shared by both NLU engines."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

TIME_RE = re.compile(
    r"\b(?P<h>[01]?\d|2[0-3])(?:[:.](?P<m>[0-5]\d))?\s*(?P<ampm>a\.?m\.?|p\.?m\.?)?(?![\d])", re.I)
ARRIVE_WORDS = re.compile(r"\b(by|before|arrive|arriving|reach|reaching|be there|latest|no later than)\s*$", re.I)
DEPART_WORDS = re.compile(r"\b(at|after|leave|leaving|depart|departing|from|around|starting)\s*$", re.I)


def _to_hhmm(h: int, m: int, ampm: str | None) -> str | None:
    if ampm:
        ampm = ampm.lower().replace(".", "")
        if not 1 <= h <= 12:
            return None
        if ampm == "pm" and h != 12:
            h += 12
        if ampm == "am" and h == 12:
            h = 0
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return None
    return f"{h:02d}:{m:02d}"


def normalise_time(value: str) -> str | None:
    """Accepts '18:30', '6:30 pm', '9am', '9' -> 'HH:MM' or None."""
    found = extract_time(value)
    return found["time"] if found else None


def extract_time(text: str, now: datetime | None = None) -> dict | None:
    """Find the first time expression. Returns {time, time_type, span} or None."""
    low = text.lower()
    m = re.search(r"\bin (\d{1,3}) ?(min|mins|minutes)\b", low)
    if m and now is not None:
        t = now + timedelta(minutes=int(m.group(1)))
        return {"time": t.strftime("%H:%M"), "time_type": "depart", "span": m.span()}
    for word, hhmm in (("noon", "12:00"), ("midday", "12:00")):
        idx = low.find(word)
        if idx >= 0:
            before = low[:idx]
            tt = "arrive" if ARRIVE_WORDS.search(before) else "depart"
            return {"time": hhmm, "time_type": tt, "span": (idx, idx + len(word))}
    for m in TIME_RE.finditer(low):
        h, mm, ampm = int(m.group("h")), int(m.group("m") or 0), m.group("ampm")
        before = low[: m.start()]
        # bare numbers count as times only after a time cue ("at 9", "by 6") or with ':'
        has_cue = ARRIVE_WORDS.search(before) or DEPART_WORDS.search(before)
        if not ampm and not m.group("m") and not has_cue:
            continue
        # "bus 10", "option 2", "route 21" are not times
        if re.search(r"\b(bus|route|line|option|number|no|platform|b)\s*$", before):
            continue
        if not ampm and not m.group("m"):
            # bare hour: 1-6 -> afternoon/evening, 7-11 -> morning, 12 -> noon
            if 1 <= h <= 6:
                h += 12
        hhmm = _to_hhmm(h, mm, ampm)
        if not hhmm:
            continue
        tt = "arrive" if ARRIVE_WORDS.search(before) else "depart"
        return {"time": hhmm, "time_type": tt, "span": m.span()}
    if re.search(r"\b(right )?now\b|\basap\b|\bimmediately\b", low):
        t = now or datetime.now()
        return {"time": t.strftime("%H:%M"), "time_type": "depart", "span": None, "now": True}
    return None


def extract_date_keyword(text: str) -> str | None:
    low = text.lower()
    if "day after tomorrow" in low:
        return "day after tomorrow"
    if re.search(r"\btomorrow\b|\btmrw\b|\btomorow\b", low):
        return "tomorrow"
    if re.search(r"\btoday\b|\btonight\b|\bthis (morning|evening|afternoon)\b", low):
        return "today"
    m = re.search(r"\b(next )?(" + "|".join(WEEKDAYS) + r")\b", low)
    if m:
        return (m.group(1) or "") + m.group(2)
    m = re.search(r"\b(20\d\d-\d\d-\d\d)\b", low)
    if m:
        return m.group(1)
    return None


def normalise_date_keyword(value: str) -> str | None:
    v = value.strip().lower()
    if re.fullmatch(r"20\d\d-\d\d-\d\d", v):
        try:
            date.fromisoformat(v)
            return v
        except ValueError:
            return None
    return extract_date_keyword(v)


def resolve_date(keyword: str | None, today: date) -> str:
    """Keyword -> ISO date relative to 'today'."""
    if not keyword or keyword == "today":
        return today.isoformat()
    if keyword == "tomorrow":
        return (today + timedelta(days=1)).isoformat()
    if keyword == "day after tomorrow":
        return (today + timedelta(days=2)).isoformat()
    if re.fullmatch(r"20\d\d-\d\d-\d\d", keyword):
        return keyword
    strict = keyword.startswith("next ")
    name = keyword.replace("next ", "")
    if name in WEEKDAYS:
        delta = (WEEKDAYS.index(name) - today.weekday()) % 7
        if delta == 0 and strict:
            delta = 7
        return (today + timedelta(days=delta)).isoformat()
    return today.isoformat()
