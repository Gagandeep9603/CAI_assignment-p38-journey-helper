"""Deterministic rule-based NLU.

Used when no Gemini key is configured, and as the automatic fallback when the
LLM call fails or returns invalid output. It also makes the whole system
testable offline with fixed, reproducible behaviour.
"""
from __future__ import annotations

import difflib
import re
from datetime import datetime

from . import timeparse
from .schema import NLUResult

ORIGIN_CUES = ("from", "leaving", "starting", "start", "depart", "departing", "im at", "i am at",
               "currently at", "i m at", "starting at", "start at", "leave")
DEST_CUES = ("to", "towards", "till", "reach", "reaching", "go", "get", "head", "take me", "back",
             "going", "for", "into")
AT_CUES = ("at", "near", "outside")
PLACE_LABEL_WORDS = {"home": "home", "work": "work", "office": "work", "college": "college"}
LABEL_CONTEXT = ("to", "from", "at", "my", "the", "go", "get", "head", "back", "reach", "towards",
                 "leave", "leaving", "near", "reaching", "for", "me", "take me")

CAPTURE_STOP = {
    "from", "to", "at", "by", "on", "in", "via", "using", "with", "and", "please", "tomorrow",
    "today", "tonight", "now", "leaving", "around", "before", "after", "metro", "bus", "only",
    "instead", "fastest", "cheapest", "quickest", "asap", "pm", "am", "then", "station", "stop",
    "is", "for", "or", "but", "so", "next", "this", "that", "if", "when", "line",
} | set(timeparse.WEEKDAYS)
CAPTURE_SKIP_FIRST = {"go", "get", "travel", "reach", "be", "know", "take", "see", "leave", "plan",
                      "change", "check", "find", "catch", "ride", "me", "a", "an", "work", "do",
                      "make", "use", "avoid", "my", "it", "there", "here", "come", "visit", "head",
                      "over", "you", "us", "them", "help", "start", "book", "pay"}
FUZZY_STOPWORDS = {"from", "towards", "tomorrow", "today", "tonight", "metro", "train", "buses",
                   "please", "route", "option", "should", "would", "could", "about", "where",
                   "when", "what", "which", "there", "their", "leave", "leaving", "after", "before",
                   "arrive", "reach", "quickest", "fastest", "cheapest", "change", "changes",
                   "transfers", "travel", "journey", "times", "timing", "timings", "departures",
                   "next", "only", "stairs", "wheelchair", "accessible", "instead", "again", "trip",
                   "same", "thanks", "hello", "morning", "evening", "night", "afternoon", "remember",
                   "always", "prefer", "first", "second", "third", "need", "want", "going", "help",
                   "station", "stop", "line", "bus", "take", "with", "plan", "planning", "know"} | \
                  set(timeparse.WEEKDAYS)

OUT_OF_SCOPE = re.compile(
    r"\b(weather|rain(ing)?|flight|flights|taxi|cab|uber|ola|rapido|hotel|joke|movie|recipe|cricket|"
    r"news|stock|share price|book (a|my|me)|buy (a )?ticket|pay|payment|refund|live location|"
    r"where is (the|my) bus( now)?|delay(ed)?|is .* running late|traffic|parking|restaurant|food)\b", re.I)
MODIFY_WORDS = re.compile(r"\b(instead|change|switch|what about|how about|and on|and at|and if|"
                          r"rather|earlier|later|what if|actually|update)\b", re.I)
TRAVEL_WORDS = re.compile(r"\b(how (do|can|should) i (get|go|reach|travel)|route|journey|travel|"
                          r"go to|get to|take me|directions|way to|trip)\b", re.I)
ORDINALS = {"first": 1, "1st": 1, "second": 2, "2nd": 2, "third": 3, "3rd": 3, "one": 1, "two": 2, "three": 3}


def _clean(text: str) -> str:
    text = text.lower().replace("'", "").replace("’", "")
    text = re.sub(r"[^a-z0-9: ]+", " ", text)
    return " ".join(text.split())


def _ends_with_cue(before: str, cues) -> bool:
    before = re.sub(r"(\s+(the|a|an))+\s*$", "", " " + before).strip()
    return any(before == c or before.endswith(" " + c) for c in cues)


class RuleNLU:
    def __init__(self, network):
        self.net = network
        self.aliases = sorted(network.alias_index, key=len, reverse=True)
        self.fuzzy_aliases = [a for a in network.alias_index if len(a) >= 4]

    # ------------------------------------------------------------------ places
    def _mentions(self, clean: str) -> list[dict]:
        """Find stop / saved-place mentions as character spans in the cleaned text."""
        found, taken = [], []

        def free(s, e):
            return all(e <= ts or s >= te for ts, te in taken)

        for alias in self.aliases:
            for m in re.finditer(r"\b" + re.escape(alias) + r"\b", clean):
                if free(*m.span()):
                    found.append({"start": m.start(), "end": m.end(), "text": self.net.stop_name(
                        self.net.alias_index[alias]), "kind": "stop"})
                    taken.append(m.span())
        for word, label in PLACE_LABEL_WORDS.items():
            for m in re.finditer(r"\b" + word + r"\b", clean):
                before = clean[: m.start()].strip()
                if (before == "" and clean.strip() == word) or _ends_with_cue(before, LABEL_CONTEXT):
                    if free(*m.span()):
                        found.append({"start": m.start(), "end": m.end(), "text": label, "kind": "label"})
                        taken.append(m.span())
        # fuzzy pass for typos ("airprot", "stadum")
        tokens = [(m.group(), m.start(), m.end()) for m in re.finditer(r"[a-z]+", clean)]
        for n in (2, 1):
            for i in range(len(tokens) - n + 1):
                window = tokens[i: i + n]
                phrase = " ".join(t[0] for t in window)
                s, e = window[0][1], window[-1][2]
                if not free(s, e) or any(t[0] in FUZZY_STOPWORDS or len(t[0]) < 4 for t in window):
                    continue
                close = difflib.get_close_matches(phrase, self.fuzzy_aliases, n=1, cutoff=0.84)
                if close:
                    found.append({"start": s, "end": e, "text": self.net.stop_name(
                        self.net.alias_index[close[0]]), "kind": "stop", "fuzzy": phrase})
                    taken.append((s, e))
        found.sort(key=lambda x: x["start"])
        for f in found:
            before = clean[: f["start"]]
            if _ends_with_cue(before, ORIGIN_CUES):
                f["role"] = "origin"
            elif _ends_with_cue(before, DEST_CUES):
                f["role"] = "destination"
            elif _ends_with_cue(before, AT_CUES):
                f["role"] = "at"
            else:
                f["role"] = None
        return found

    def _unknown_captures(self, clean: str, mentions: list[dict]) -> list[dict]:
        """Capture unknown place names after 'from'/'to' (e.g. 'to gotham tower')."""
        caps = []
        for m in re.finditer(r"\b(from|to|towards)\s+", clean):
            rest = clean[m.end():].split()
            words = []
            for w in rest:
                if w in CAPTURE_STOP or re.fullmatch(r"\d.*", w):
                    break
                words.append(w)
                if len(words) == 3:
                    break
            if not words or words[0] in CAPTURE_SKIP_FIRST:
                continue
            while words and words[0] == "the":
                words = words[1:]
            if not words:
                continue
            start = m.end()
            end = start + len(" ".join(words))
            if any(not (end <= x["start"] or start >= x["end"]) for x in mentions):
                continue
            caps.append({"start": start, "end": end, "text": " ".join(words), "kind": "unknown",
                         "role": "origin" if m.group(1) == "from" else "destination"})
        return caps

    # ------------------------------------------------------------------ main
    def parse(self, text: str, ctx: dict | None = None, now: datetime | None = None) -> NLUResult:
        ctx = ctx or {}
        now = now or datetime.now()
        low = text.lower()
        r = NLUResult(source="rules")

        tinfo = timeparse.extract_time(text, now)
        masked = text
        if tinfo:
            r.time, r.time_type = tinfo["time"], tinfo["time_type"]
            if tinfo.get("span"):
                s, e = tinfo["span"]
                masked = text[:s] + " " * (e - s) + text[e:]
        r.date = timeparse.extract_date_keyword(low)
        self._preferences(low, r)
        clean = _clean(masked)

        mentions = self._mentions(clean)
        mentions += self._unknown_captures(clean, mentions)
        mentions.sort(key=lambda x: x["start"])
        self._assign_roles(r, mentions, ctx)

        r.intent = self._intent(low, clean, r, mentions, ctx)
        return r

    def _preferences(self, low: str, r: NLUResult) -> None:
        if re.search(r"fewest (changes|transfers)|least (changes|transfers)|no (changes|transfers)|"
                     r"minimum (changes|transfers)|\bdirect\b|fewer (changes|transfers)", low):
            r.preference = "fewest_transfers"
        elif re.search(r"\b(fastest|quickest|shortest|quick)\b", low):
            r.preference = "fastest"
        elif re.search(r"\b(cheapest|cheap|lowest fare|least expensive|cheaper)\b", low):
            r.preference = "cheapest"
        if re.search(r"\b(metro only|only (the )?metro|by metro|avoid (the )?bus(es)?|no bus(es)?|"
                     r"metro please|use (the )?metro|prefer (the )?metro)\b", low):
            r.modes = ["metro"]
        elif re.search(r"\b(bus only|only (the )?bus(es)?|by bus|avoid (the )?metro|no metro|"
                       r"use (the )?bus|prefer (the )?bus(es)?)\b", low):
            r.modes = ["bus"]
        elif re.search(r"\b(any mode|bus or metro|metro or bus|either mode)\b", low):
            r.modes = ["bus", "metro"]
        if re.search(r"(stairs are fine|dont need step.?free|don't need step.?free|no need for step.?free)", low):
            r.accessible = False
        elif re.search(r"\b(wheelchair|step.?free|accessible|no stairs|avoid stairs|lift|elevator|pram|stroller)\b", low):
            r.accessible = True
        for alias, line_id in sorted(self.net.line_alias_index.items(), key=lambda x: -len(x[0])):
            if len(alias) >= 3 and re.search(r"\b" + re.escape(alias) + r"\b", low):
                r.line = line_id
                break
        if re.search(r"\b(always|from now on|by default|my default|i prefer|i use a wheelchair|"
                     r"remember (that )?i|i always)\b", low):
            r.standing = True

    def _assign_roles(self, r: NLUResult, mentions: list[dict], ctx: dict) -> None:
        unroled, dest_start = [], None
        for m in mentions:
            role = m["role"]
            if role == "origin" and r.origin is None:
                r.origin = m["text"]
            elif role == "destination" and r.destination is None:
                r.destination, dest_start = m["text"], m["start"]
            elif role == "at" and r.stop is None:
                r.stop = m["text"]
            else:
                unroled.append(m)
        if unroled:
            if r.origin is None and r.destination is not None and dest_start is not None \
                    and unroled[0]["start"] < dest_start:
                r.origin = unroled.pop(0)["text"]
            elif r.origin is None and r.destination is None and len(unroled) >= 2:
                r.origin, r.destination = unroled[0]["text"], unroled[1]["text"]
                unroled = unroled[2:]
            elif r.origin is not None and r.destination is None:
                r.destination = unroled.pop(0)["text"]
        if unroled and not (r.origin or r.destination):
            r.place = unroled[0]["text"]

    def _intent(self, low: str, clean: str, r: NLUResult, mentions: list[dict], ctx: dict) -> str:
        has_places = bool(r.origin or r.destination or r.place or r.stop)
        has_trip = bool(ctx.get("trip", {}).get("origin_id") or ctx.get("trip", {}).get("destination_id"))
        has_prefs = r.preference is not None or r.modes is not None or r.accessible is not None

        # 1. answering a clarification between candidate stops
        cands = ctx.get("pending_candidates") or []
        if cands:
            for i, name in enumerate(cands, 1):
                if name.lower() in clean:
                    r.place = name
                    return "provide_info"
            for word, idx in ORDINALS.items():
                if re.search(r"\b" + word + r"\b", clean) and idx <= len(cands):
                    r.place = cands[idx - 1]
                    return "provide_info"
        if re.search(r"\b(reset|start over|clear (the )?(chat|trip|conversation)|new trip|start again)\b", low):
            return "reset"
        if re.search(r"\bhelp\b|what can you do|how does this work|what do you do|\bmenu\b", low):
            return "help"
        m = re.search(r"\bforget\b(?: about)?(?: my)?\s*(home|work|office|college|preferences|"
                      r"preference|everything|all|me)?", low)
        if m:
            target = (m.group(1) or "all").replace("preference", "preferences").replace("preferencess", "preferences")
            r.forget_target = {"office": "work", "everything": "all", "me": "all"}.get(target, target)
            return "forget_memory"
        if self._save_place(low, r):
            r.origin = r.destination = r.place = r.stop = None
            return "save_place"
        if re.search(r"what do you (know|remember)|do you remember|my (saved )?(places|profile|preferences|"
                     r"details|settings)|what('s| is) my (home|work|office|college)|where do i live|"
                     r"what have you saved", low):
            return "recall_memory"
        if OUT_OF_SCOPE.search(low):
            return "out_of_scope"
        if re.match(r"^(hi|hello|hey|hii|good (morning|afternoon|evening)|namaste|greetings)\b", low) \
                and not has_places and not r.time:
            return "greeting"
        if re.match(r"^(thanks|thank you|thx|bye|goodbye|ok thanks|thats all|that's all|see you)\b", low) \
                and not has_places:
            return "goodbye"
        if r.standing and has_prefs and not (r.origin or r.destination):
            return "set_preference"
        if re.search(r"same (trip|route|journey)|repeat (my )?(last|previous) (trip|journey|route)|"
                     r"usual (trip|route)|last trip again|my last trip", low):
            return "repeat_last_trip"
        if ctx.get("has_options"):
            m = re.search(r"\b(option|route|choice|number)\s*(\d)\b", low)
            if m:
                r.option_index = int(m.group(2))
                return "select_option"
            m = re.search(r"\b(first|second|third|1st|2nd|3rd)\b\s*(one|option|route)?", low)
            if m and (m.group(2) or len(clean.split()) <= 4 or "detail" in low or "show" in low):
                r.option_index = ORDINALS[m.group(1)]
                return "select_option"
        departures_cue = re.search(r"\bnext (bus|metro|train|departure|one|service)e?s?\b|\bdepartures?\b|"
                                   r"\btimings?\b|\bwhen (is|does) the (next|first|last)\b|"
                                   r"\bwhen does .* leave\b|\bschedule (at|for|from)\b", low)
        more_cue = re.search(r"\b(after that|later ones?|the one after|more departures|any later|"
                             r"next few|and then|what else|more)\b", low)
        if departures_cue and not (r.origin and r.destination):
            r.stop = r.stop or r.origin or r.place or r.destination
            r.origin = r.destination = r.place = None
            if re.search(r"\bbus(es)?\b", low) and not r.line:
                r.modes = ["bus"]
            elif re.search(r"\b(metro|train)s?\b", low) and not r.line:
                r.modes = ["metro"]
            return "next_departures"
        if (r.line or r.modes) and ctx.get("last_intent") == "next_departures" \
                and not (r.origin or r.destination or r.place or r.stop):
            return "next_departures"   # refine the previous departures list ("only blue line")
        if more_cue and ctx.get("last_departures_stop") and not (r.origin or r.destination):
            r.more = True
            r.stop = r.stop or r.place
            r.place = None
            return "next_departures"
        if r.origin or r.destination:
            if r.stop and not r.origin:
                r.origin, r.stop = r.stop, None
            if has_trip and MODIFY_WORDS.search(low) and not (r.origin and r.destination):
                return "modify_trip"
            return "plan_trip"
        if r.stop and not ctx.get("pending_slot"):
            # "I'm at X" / "at X" without a departures cue: treat as origin of a trip
            r.origin, r.stop = r.stop, None
            return "plan_trip"
        pending = ctx.get("pending_slot")
        if pending in ("origin", "destination", "stop", "place_stop"):
            if r.place or r.stop:
                r.place = r.place or r.stop
                r.stop = None
                return "provide_info"
            words = clean.split()
            if 0 < len(words) <= 4 and not (r.time or has_prefs):
                r.place = " ".join(w for w in words if w not in ("the", "at", "from", "to", "its", "it", "is"))
                return "provide_info"
        if has_trip and (r.time or r.date or has_prefs or MODIFY_WORDS.search(low)):
            return "modify_trip"
        if r.place:
            r.destination, r.place = r.place, None
            return "plan_trip"
        if TRAVEL_WORDS.search(low) or ((r.time or has_prefs) and not has_trip):
            return "plan_trip"
        return "unknown"

    def _save_place(self, low: str, r: NLUResult) -> bool:
        patterns = [
            (r"\b(?:save|set|remember|mark|store)\s+(.+?)\s+as\s+(?:my\s+)?(home|work|office|college)\b", 1, 2),
            (r"\b(?:set|save|change)\s+(?:my\s+)?(home|work|office|college)\s+(?:to|as)\s+(.+)", 2, 1),
            (r"\bmy\s+(home|work|office|college)\s+(?:stop\s+)?(?:is|=)\s+(?:at\s+|near\s+)?(.+)", 2, 1),
            (r"\bi\s+(?:live|stay)\s+(?:near|at|in|close to)\s+(.+)", 1, None),
            (r"\bi\s+(?:work|study)\s+(?:near|at|in)\s+(.+)", 1, None),
        ]
        for pat, stop_g, label_g in patterns:
            m = re.search(pat, low)
            if m:
                stop_text = m.group(stop_g).strip(" .!?")
                if label_g:
                    label = m.group(label_g)
                elif "live" in pat or "stay" in pat:
                    label = "home"
                else:
                    label = "college" if "study" in m.group(0) else "work"
                r.place_label = "work" if label == "office" else label
                r.place_stop = re.sub(r"\b(stop|station|please)\b", "", stop_text).strip()
                return True
        return False
