"""Controlled response templates.

All user-facing wording lives here. Facts inside responses (times, lines,
stops, fares) are only ever filled in from validated tool results, so the
assistant cannot state a departure that the timetable does not contain.
"""
from __future__ import annotations

from datetime import date

PREF_LABEL = {"fastest": "fastest first", "fewest_transfers": "fewest changes first",
              "cheapest": "cheapest first"}
REASON_TEXT = {
    "no_connection": "these two stops are not connected within two changes",
    "no_accessible_route": "there is no step-free route between these stops (some stops on the way have stairs only)",
    "no_mode_route": "there is no route using only the transport mode you asked for",
    "no_service_time": "no service can complete this journey at the requested time",
}
NOTICE = "Note: timetables and fares are synthetic demo data for Sahyadri City."


def nice_date(iso: str) -> str:
    return date.fromisoformat(iso).strftime("%A %d %b")


def greeting(name_hint: str | None = None) -> str:
    return ("Hello! I'm the Sahyadri City journey helper. I can plan metro and bus journeys, show the next "
            "departures from a stop, and remember your home or work stop and travel preferences. "
            "Where would you like to go?")


def help_text() -> str:
    return ("Here is what I can do:\n"
            "- Plan a journey: 'From Airport to City Hospital at 6 pm'\n"
            "- Arrive by a time: 'I need to reach Harbour by 9:30 tomorrow'\n"
            "- Change the plan: 'what about Sunday?', 'fewest changes', 'metro only'\n"
            "- Next departures: 'next metro from Central Station', then 'after that?'\n"
            "- Remember things: 'save Green Park as home', 'I always need step-free routes'\n"
            "- Recall or forget: 'what do you remember?', 'forget my home'")


def ask_origin(places: dict, net) -> str:
    hint = ""
    if places:
        saved = ", ".join(f"'{k}' ({net.stop_name(v)})" for k, v in places.items())
        hint = f" You can also say {saved}."
    return "Where are you starting from?" + hint


def ask_destination() -> str:
    return "Where would you like to go?"


def ask_stop() -> str:
    return "Which stop do you want departures for?"


def clarify(query: str, candidates: list[dict]) -> str:
    names = [c["name"] for c in candidates]
    joined = " or ".join(names) if len(names) <= 2 else ", ".join(names[:-1]) + " or " + names[-1]
    return f"'{query}' matches more than one stop. Did you mean {joined}?"


def not_found(query: str, candidates: list[dict], net) -> str:
    if candidates:
        names = " or ".join(c["name"] for c in candidates[:2])
        return f"I couldn't find a stop called '{query}'. Did you mean {names}?"
    all_names = ", ".join(sorted(s.name for s in net.stops.values()))
    return f"I couldn't find a stop called '{query}' on this network. Known stops are: {all_names}."


def unknown_label(label: str) -> str:
    return (f"You haven't saved a {label} stop yet. Which stop is your {label}? "
            f"(You can also say 'save Green Park as {label}'.)")


def same_stop(name: str) -> str:
    return f"You're already at {name} - the start and the destination are the same stop."


def render_leg(leg: dict, first: bool) -> str:
    stops = f"{leg['n_stops']} stop" + ("" if leg["n_stops"] == 1 else "s")
    prefix = "  - " if first else "  - change, "
    return (f"{prefix}{leg['depart']} {leg['line_name']} from {leg['board_name']} towards "
            f"{leg['towards']}, {stops} -> {leg['alight_name']} ({leg['arrive']})")


def render_option(i: int, opt: dict) -> str:
    changes = "direct" if opt["transfers"] == 0 else (
        f"{opt['transfers']} change" + ("" if opt["transfers"] == 1 else "s"))
    head = (f"Option {i}: {opt['depart']} -> {opt['arrive']} ({opt['duration_min']} min, {changes}, "
            f"Rs {opt['fare']})")
    legs = [render_leg(leg, k == 0) for k, leg in enumerate(opt["legs"])]
    return "\n".join([head] + legs)


def journey_options(net, trip: dict, options: list[dict], applied: list[str]) -> str:
    o, d = net.stop_name(trip["origin_id"]), net.stop_name(trip["destination_id"])
    when = ("arriving by " if trip["time_type"] == "arrive" else "leaving after ") + trip["time"]
    head = f"Journeys from {o} to {d} on {nice_date(trip['date'])}, {when} ({PREF_LABEL[trip['preference']]}):"
    if applied:
        head += "\n(" + "; ".join(applied) + ")"
    body = "\n".join(render_option(i, opt) for i, opt in enumerate(options, 1))
    pick = "'option 2'" if len(options) > 1 else "'option 1'"
    tail = f"Say {pick} for step-by-step details, or change the time, day, mode or preference."
    return f"{head}\n{body}\n{tail}"


def option_detail(net, i: int, opt: dict) -> str:
    lines = [f"Option {i} step by step:"]
    for k, leg in enumerate(opt["legs"]):
        if k > 0:
            lines.append(f"  Walk to the {leg['line_name']} platform at {leg['board_name']} (allow a few minutes).")
        lines.append(f"  {leg['depart']}  Board {leg['line_name']} at {leg['board_name']} (towards {leg['towards']}).")
        lines.append(f"  {leg['arrive']}  Get off at {leg['alight_name']} after {leg['n_stops']} "
                     f"stop{'s' if leg['n_stops'] != 1 else ''}. Fare Rs {leg['fare']}.")
    lines.append(f"Total: {opt['duration_min']} min, Rs {opt['fare']}.")
    return "\n".join(lines)


def no_route(net, trip: dict, result: dict) -> str:
    o, d = net.stop_name(trip["origin_id"]), net.stop_name(trip["destination_id"])
    reason = REASON_TEXT.get(result.get("reason"), "no route was found")
    text = f"I couldn't find a journey from {o} to {d}: {reason}."
    if result.get("reason") == "no_service_time":
        first = result.get("first_service_today")
        if not first:
            text += f" There is no service from {o} on this day."
        elif trip["time"] < first:
            text += f" Services from {o} start at {first}."
        else:
            text += f" The last connections have already left; the first service from {o} that day is at {first}."
        text += " Try a different time or another day."
    elif result.get("reason") == "no_accessible_route":
        text += " Say 'stairs are fine' if you can manage steps."
    elif result.get("reason") == "no_mode_route":
        text += " Say 'any mode' to include both metro and bus."
    return text


def departures(result: dict, trip_date: str, after: str, filt: str | None) -> str:
    stop = result["stop_name"]
    scope = f" ({filt})" if filt else ""
    if result["status"] != "ok":
        first = result.get("first_service_today")
        msg = f"There are no more departures{scope} from {stop} after {after} on {nice_date(trip_date)}."
        if first:
            msg += f" The first service that day is at {first}."
        return msg
    rows = "\n".join(f"  - {r['time']}  {r['line_name']} towards {r['towards']}" for r in result["departures"])
    return (f"Next departures{scope} from {stop} after {after} on {nice_date(trip_date)}:\n{rows}\n"
            "Say 'after that?' for later departures.")


def memory_summary(net, profile: dict, last_trip: dict | None, trips: int) -> str:
    parts = []
    places = profile.get("places", {})
    prefs = profile.get("prefs", {})
    if places:
        parts.append("Saved places: " + ", ".join(f"{k} = {net.stop_name(v)}" for k, v in places.items()))
    pref_bits = []
    if prefs.get("accessible"):
        pref_bits.append("step-free routes only")
    if prefs.get("modes"):
        pref_bits.append(" and ".join(prefs["modes"]) + " only" if len(prefs["modes"]) == 1 else "any mode")
    if prefs.get("preference"):
        pref_bits.append(PREF_LABEL[prefs["preference"]].replace(" first", ""))
    if pref_bits:
        parts.append("Standing preferences: " + ", ".join(pref_bits))
    if last_trip:
        parts.append(f"Last planned trip: {net.stop_name(last_trip['origin_id'])} to "
                     f"{net.stop_name(last_trip['destination_id'])} ({trips} trip(s) planned so far)")
    if not parts:
        return "I don't have anything saved for you yet. Try 'save Green Park as home'."
    return "Here's what I remember about you:\n- " + "\n- ".join(parts)


def out_of_scope() -> str:
    return ("That's outside what I can do. I only help with journeys and departures on the Sahyadri City "
            "metro and bus network - I can't book or pay for tickets, show live vehicle positions or delays, "
            "or answer general questions.")


def unknown() -> str:
    return ("Sorry, I didn't understand that. Try 'From Airport to City Hospital at 6 pm', "
            "'next metro from Central Station', or say 'help'.")


def input_error(code: str, max_chars: int) -> str:
    return {
        "empty": "Your message was empty. Where would you like to go?",
        "too_long": f"That message is too long (over {max_chars} characters). Please keep it short, "
                    "for example 'From Airport to Stadium at 9 am'.",
        "no_letters": "I couldn't read that message. Please type a stop name or a question.",
    }[code]


def tool_failure() -> str:
    return "Something went wrong while checking the timetable, so I can't give a reliable answer right now. Please try again."
