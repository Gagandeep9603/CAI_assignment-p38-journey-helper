"""Output validation: checks every reply before it reaches the user."""
from __future__ import annotations

import re


def _m(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def validate_options(options: list[dict], net, trip: dict) -> list[str]:
    """Returns a list of problems (empty list = journey options are consistent)."""
    problems = []
    for i, opt in enumerate(options, 1):
        legs = opt.get("legs", [])
        if not legs:
            problems.append(f"option {i} has no legs")
            continue
        if legs[0]["board_id"] != trip["origin_id"] or legs[-1]["alight_id"] != trip["destination_id"]:
            problems.append(f"option {i} does not connect origin and destination")
        for k, leg in enumerate(legs):
            if leg["board_id"] not in net.stops or leg["alight_id"] not in net.stops:
                problems.append(f"option {i} leg {k+1} uses an unknown stop")
            if leg["line_id"] not in net.lines:
                problems.append(f"option {i} leg {k+1} uses an unknown line")
            if _m(leg["arrive"]) < _m(leg["depart"]):
                problems.append(f"option {i} leg {k+1} arrives before it departs")
            if k > 0 and _m(leg["depart"]) < _m(legs[k - 1]["arrive"]):
                problems.append(f"option {i} leg {k+1} departs before the previous leg arrives")
            if k > 0 and leg["board_id"] != legs[k - 1]["alight_id"]:
                problems.append(f"option {i} leg {k+1} does not start where the previous leg ended")
        if trip["time_type"] == "depart" and _m(opt["depart"]) < _m(trip["time"]):
            problems.append(f"option {i} departs before the requested time")
        if trip["time_type"] == "arrive" and _m(opt["arrive"]) > _m(trip["time"]):
            problems.append(f"option {i} arrives after the deadline")
    return problems


def validate_text(text: str, secrets: list[str]) -> list[str]:
    problems = []
    if not text or not text.strip():
        problems.append("empty response")
    if len(text) > 2500:
        problems.append("response too long")
    for s in secrets:
        if s and len(s) > 8 and s in text:
            problems.append("response contains a secret")
    if re.search(r"\{[a-z_]+\}", text):
        problems.append("unfilled template placeholder")
    return problems
