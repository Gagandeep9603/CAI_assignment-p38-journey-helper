"""Goal-directed decision logic.

The policy is the 'decide' and 'act' part of the agent loop. Its goal is a
complete, valid journey answer: it fills slots across turns, asks for what is
missing, resolves references with memory, chooses which tool to call and
turns tool results into controlled responses.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..memory.state import DialogueState, TripSlots
from ..nlu import timeparse
from ..nlu.schema import NLUResult
from ..transit.network import hhmm_to_min, min_to_hhmm
from . import responses as R
from .validator import validate_options

LABELS = ("home", "work", "college")


@dataclass
class Outcome:
    text: str = ""
    options: list = field(default_factory=list)
    departures: dict | None = None
    tool_calls: list = field(default_factory=list)
    suggestions: list = field(default_factory=list)
    memory_events: list = field(default_factory=list)
    validation_problems: list = field(default_factory=list)


class DialoguePolicy:
    def __init__(self, network, registry, store, clock):
        self.net = network
        self.tools = registry
        self.store = store
        self.clock = clock

    # =============================================================== entry point
    def act(self, nlu: NLUResult, state: DialogueState, profile: dict) -> Outcome:
        out = Outcome()
        handler = getattr(self, f"_on_{nlu.intent}", self._on_unknown)
        handler(nlu, state, profile, out)
        state.last_intent = nlu.intent
        return out

    # =============================================================== helpers
    def _call(self, out: Outcome, name: str, args: dict):
        result = self.tools.call(name, args)
        out.tool_calls.append(result)
        return result

    def _lookup(self, text: str, profile: dict, out: Outcome) -> tuple[str | None, dict]:
        """Free text or saved label -> (stop_id, info). info explains a failure."""
        key = text.strip().lower()
        key = "work" if key == "office" else key
        if key in LABELS:
            stop_id = profile["places"].get(key)
            if stop_id:
                out.memory_events.append(f"used saved place {key} = {self.net.stop_name(stop_id)}")
                return stop_id, {}
            return None, {"status": "label_missing", "label": key}
        res = self._call(out, "resolve_stop", {"query": text})
        if not res.ok:
            return None, {"status": "error"}
        if res.data["status"] in ("exact", "fuzzy"):
            return res.data["stop_id"], res.data
        return None, res.data

    def _clarify(self, info: dict, text: str, slot: str, state: DialogueState, out: Outcome) -> None:
        state.pending_slot = slot
        status = info.get("status")
        shown = text.title() if text.islower() else text
        if status == "label_missing":
            state.pending_label = info["label"]
            out.text = R.unknown_label(info["label"])
        elif status == "ambiguous":
            state.pending_candidates = info["candidates"]
            out.text = R.clarify(shown, info["candidates"])
            out.suggestions = [c["name"] for c in info["candidates"]]
        elif status == "not_found":
            state.pending_candidates = info["candidates"]
            out.text = R.not_found(shown, info["candidates"], self.net)
            out.suggestions = [c["name"] for c in info["candidates"]]
        else:
            out.text = R.tool_failure()

    def _resolve(self, text: str, slot: str, state: DialogueState, profile: dict, out: Outcome) -> str | None:
        stop_id, info = self._lookup(text, profile, out)
        if stop_id is None:
            self._clarify(info, text, slot, state, out)
        return stop_id

    def _clear_pending(self, state: DialogueState) -> None:
        state.pending_slot, state.pending_candidates, state.pending_label = None, [], None

    def _notice(self, state: DialogueState, out: Outcome) -> None:
        if not state.notice_shown:
            out.text += "\n" + R.NOTICE
            state.notice_shown = True

    def _apply_time_fields(self, nlu: NLUResult, trip: TripSlots) -> None:
        if nlu.time:
            trip.time = nlu.time
            trip.time_type = nlu.time_type or "depart"
        elif nlu.time_type:
            trip.time_type = nlu.time_type
        if nlu.date:
            trip.date = timeparse.resolve_date(nlu.date, self.clock.now().date())
        if nlu.preference:
            trip.preference = nlu.preference
        if nlu.modes:
            trip.modes = nlu.modes
        if nlu.accessible is not None:
            trip.accessible = nlu.accessible

    def _maybe_save_standing(self, nlu: NLUResult, state: DialogueState, profile: dict, out: Outcome) -> None:
        if nlu.standing and (nlu.preference or nlu.modes or nlu.accessible is not None):
            new = self.store.set_prefs(state.user_id, preference=nlu.preference, modes=nlu.modes,
                                       accessible=nlu.accessible)
            profile.update(new)
            out.memory_events.append(f"saved standing preferences {new['prefs']}")

    # =============================================================== trip planning
    def _on_plan_trip(self, nlu, state, profile, out, fresh=True):
        trip = state.trip
        if fresh and (nlu.origin or nlu.destination) and state.trip_answered:
            # a new request after a completed answer: keep the place not mentioned,
            # reset time and per-trip preferences
            keep_origin = trip.origin_id if not nlu.origin else None
            keep_dest = trip.destination_id if not nlu.destination else None
            state.trip = trip = TripSlots(origin_id=keep_origin, destination_id=keep_dest)
            if keep_origin:
                out.memory_events.append(f"kept origin {self.net.stop_name(keep_origin)} from earlier in the conversation")
            state.last_options, state.trip_answered = [], False
        self._maybe_save_standing(nlu, state, profile, out)
        self._apply_time_fields(nlu, trip)
        failure = None
        for slot, text in (("origin", nlu.origin), ("destination", nlu.destination)):
            if text:
                stop_id, info = self._lookup(text, profile, out)
                setattr(trip, f"{slot}_id", stop_id)   # None if it failed: ask again later
                if stop_id is None and failure is None:
                    failure = (info, text, slot)
        if failure:
            self._clarify(*failure, state, out)
            return
        self._try_plan(state, profile, out)

    def _on_modify_trip(self, nlu, state, profile, out):
        if not (state.trip.origin_id or state.trip.destination_id):
            return self._on_plan_trip(nlu, state, profile, out)
        if nlu.place and not (nlu.origin or nlu.destination):
            nlu.destination = nlu.place
        out.memory_events.append("modified the current trip using conversation state")
        self._on_plan_trip(nlu, state, profile, out, fresh=False)

    def _on_provide_info(self, nlu, state, profile, out):
        slot = state.pending_slot
        place = nlu.place or nlu.origin or nlu.destination or nlu.stop
        if not place:
            return self._on_unknown(nlu, state, profile, out)
        if slot == "stop":
            nlu.stop = place
            return self._on_next_departures(nlu, state, profile, out)
        if slot == "place_stop":
            nlu.place_label, nlu.place_stop = state.pending_label, place
            return self._on_save_place(nlu, state, profile, out)
        label = state.pending_label
        if slot not in ("origin", "destination"):
            slot = "origin" if (state.trip.destination_id and not state.trip.origin_id) else "destination"
        stop_id = self._resolve(place, slot, state, profile, out)
        if stop_id is None:
            return
        if label:  # the user just told us which stop their 'home'/'work' is
            profile.update(self.store.save_place(state.user_id, label, stop_id))
            out.memory_events.append(f"saved place {label} = {self.net.stop_name(stop_id)}")
        setattr(state.trip, f"{slot}_id", stop_id)
        self._apply_time_fields(nlu, state.trip)
        self._try_plan(state, profile, out)
        if label:
            out.text = f"Saved {self.net.stop_name(stop_id)} as your {label}.\n" + out.text

    def _on_repeat_last_trip(self, nlu, state, profile, out):
        last = self.store.last_trip(state.user_id)
        if not last:
            out.text = "I don't have a previous trip saved for you yet. Where would you like to go?"
            return
        state.trip = TripSlots(origin_id=last["origin_id"], destination_id=last["destination_id"],
                               preference=last["preference"])
        state.last_options, state.trip_answered = [], False
        out.memory_events.append("reused last trip from trip history")
        self._apply_time_fields(nlu, state.trip)
        self._try_plan(state, profile, out)

    def _try_plan(self, state: DialogueState, profile: dict, out: Outcome) -> None:
        trip = state.trip
        if not trip.origin_id:
            state.pending_slot = "origin"
            out.text = R.ask_origin(profile["places"], self.net)
            out.suggestions = list(profile["places"].keys())
            return
        if not trip.destination_id:
            state.pending_slot = "destination"
            out.text = R.ask_destination()
            out.suggestions = [k for k in profile["places"] if profile["places"][k] != trip.origin_id]
            return
        self._clear_pending(state)
        if trip.origin_id == trip.destination_id:
            out.text = R.same_stop(self.net.stop_name(trip.origin_id))
            trip.destination_id = None
            state.pending_slot = "destination"
            return
        now = self.clock.now()
        prefs, applied = profile.get("prefs", {}), []
        preference = trip.preference or prefs.get("preference") or "fastest"
        if not trip.preference and prefs.get("preference"):
            applied.append(f"using your saved preference: {R.PREF_LABEL[preference].replace(' first', '')}")
        modes = trip.modes or prefs.get("modes") or ["bus", "metro"]
        if not trip.modes and prefs.get("modes"):
            applied.append(f"using your saved mode: {' and '.join(modes)} only")
        accessible = trip.accessible if trip.accessible is not None else bool(prefs.get("accessible", False))
        if trip.accessible is None and prefs.get("accessible"):
            applied.append("using your saved step-free preference")
        args = {
            "origin_id": trip.origin_id, "destination_id": trip.destination_id,
            "date": trip.date or now.date().isoformat(), "time": trip.time or now.strftime("%H:%M"),
            "time_type": trip.time_type or "depart", "preference": preference,
            "modes": sorted(modes), "accessible": accessible,
        }
        for a in applied:
            out.memory_events.append(a)
        res = self._call(out, "plan_journey", args)
        if not res.ok:
            out.text = R.tool_failure()
            return
        data = res.data
        state.trip_answered = True
        if data["status"] == "ok":
            problems = validate_options(data["options"], self.net, args)
            if problems:
                out.validation_problems = problems
                out.text = R.tool_failure()
                return
            state.last_options = data["options"]
            out.options = data["options"]
            self.store.add_trip(state.user_id, args)
            out.text = R.journey_options(self.net, args, data["options"], applied)
            out.suggestions = ["option 1 details", "fewest changes", "what about Sunday?"]
        elif data["status"] == "same_stop":
            out.text = R.same_stop(self.net.stop_name(trip.origin_id))
        else:
            state.last_options = []
            out.text = R.no_route(self.net, args, data)
        self._notice(state, out)

    # =============================================================== departures
    def _on_next_departures(self, nlu, state, profile, out):
        last = state.last_departures
        if nlu.more and last:
            stop_id, date_iso = last["stop_id"], last["date"]
            time = min_to_hhmm(min(hhmm_to_min(last["last_time"]) + 1, 23 * 60 + 59))
            line_id, mode = nlu.line or last.get("line_id"), (nlu.modes[0] if nlu.modes and len(nlu.modes) == 1
                                                              else last.get("mode"))
            out.memory_events.append(f"continued departures list for {last['stop_name']} after {last['last_time']}")
        else:
            place = nlu.stop or nlu.place
            if place:
                stop_id = self._resolve(place, "stop", state, profile, out)
                if stop_id is None:
                    return
            elif last and state.last_intent == "next_departures":
                stop_id = last["stop_id"]   # refining the previous list, e.g. "only blue line"
                out.memory_events.append(f"refined departures for {last['stop_name']}")
            elif state.trip.origin_id:
                stop_id = state.trip.origin_id
                out.memory_events.append("used trip origin as the departures stop")
            else:
                state.pending_slot = "stop"
                out.text = R.ask_stop()
                return
            now = self.clock.now()
            refine = bool(last) and not place and state.last_intent == "next_departures"
            date_iso = (timeparse.resolve_date(nlu.date, now.date()) if nlu.date
                        else (last["date"] if refine else now.date().isoformat()))
            time = nlu.time or (last.get("query_time") if refine else None) or now.strftime("%H:%M")
            line_id = nlu.line
            mode = nlu.modes[0] if nlu.modes and len(nlu.modes) == 1 else None
        self._clear_pending(state)
        args = {"stop_id": stop_id, "date": date_iso, "time": time, "count": 3}
        if line_id:
            args["line_id"] = line_id
        elif mode:
            args["mode"] = mode
        res = self._call(out, "next_departures", args)
        if not res.ok:
            out.text = R.tool_failure()
            return
        data = res.data
        filt = self.net.lines[line_id].name if line_id else (mode if mode else None)
        out.text = R.departures(data, date_iso, time, filt)
        out.departures = data
        last_time = data["departures"][-1]["time"] if data["departures"] else time
        state.last_departures = {"stop_id": stop_id, "stop_name": data["stop_name"], "date": date_iso,
                                 "last_time": last_time, "line_id": line_id, "mode": mode,
                                 "query_time": time if not (nlu.more and last) else last.get("query_time", time)}
        out.suggestions = ["after that?"]
        self._notice(state, out)

    # =============================================================== options
    def _on_select_option(self, nlu, state, profile, out):
        if not state.last_options:
            out.text = "There are no journey options to choose from yet. Where would you like to go?"
            return
        i = nlu.option_index or 1
        if not 1 <= i <= len(state.last_options):
            out.text = f"I only showed {len(state.last_options)} option(s). Which one would you like?"
            return
        out.text = R.option_detail(self.net, i, state.last_options[i - 1])
        out.options = [state.last_options[i - 1]]

    # =============================================================== memory intents
    def _on_save_place(self, nlu, state, profile, out):
        label = nlu.place_label or state.pending_label
        if not label:
            out.text = "Which label should I use - home, work or college?"
            return
        if not nlu.place_stop:
            state.pending_slot, state.pending_label = "place_stop", label
            out.text = f"Which stop should I save as your {label}?"
            return
        stop_id = self._resolve(nlu.place_stop, "place_stop", state, profile, out)
        if stop_id is None:
            state.pending_label = label
            return
        self._clear_pending(state)
        profile.update(self.store.save_place(state.user_id, label, stop_id))
        out.memory_events.append(f"saved place {label} = {self.net.stop_name(stop_id)}")
        out.text = (f"Saved {self.net.stop_name(stop_id)} as your {label}. "
                    f"Next time you can just say 'take me {label}' or 'from {label}'.")

    def _on_set_preference(self, nlu, state, profile, out):
        new = self.store.set_prefs(state.user_id, preference=nlu.preference, modes=nlu.modes,
                                   accessible=nlu.accessible)
        profile.update(new)
        out.memory_events.append(f"saved standing preferences {new['prefs']}")
        bits = []
        if nlu.accessible is True:
            bits.append("only suggest step-free routes")
        if nlu.accessible is False:
            bits.append("include routes with stairs")
        if nlu.modes:
            bits.append("use " + (" and ".join(nlu.modes)) + (" only" if len(nlu.modes) == 1 else ""))
        if nlu.preference:
            bits.append("rank journeys " + R.PREF_LABEL[nlu.preference])
        out.text = "Got it - from now on I'll " + " and ".join(bits) + "."
        if state.trip.origin_id and state.trip.destination_id:
            # apply immediately to the current trip
            state.trip.preference = state.trip.modes = state.trip.accessible = None
            follow = Outcome()
            self._try_plan(state, profile, follow)
            out.tool_calls += follow.tool_calls
            out.options = follow.options
            out.memory_events += follow.memory_events
            out.text += "\nUpdated plan for your current trip:\n" + follow.text

    def _on_recall_memory(self, nlu, state, profile, out):
        last = self.store.last_trip(state.user_id)
        out.text = R.memory_summary(self.net, profile, last, self.store.trip_count(state.user_id))
        out.memory_events.append("read long-term profile and trip history")

    def _on_forget_memory(self, nlu, state, profile, out):
        target = nlu.forget_target or "all"
        profile.update(self.store.forget(state.user_id, target))
        out.memory_events.append(f"forgot {target}")
        out.text = {
            "all": "Done - I've forgotten your saved places, preferences and trip history.",
            "preferences": "Done - I've cleared your standing travel preferences.",
        }.get(target, f"Done - I've forgotten your {target} stop.")

    # =============================================================== small talk & control
    def _on_greeting(self, nlu, state, profile, out):
        if profile["places"]:
            saved = ", ".join(f"{k} ({self.net.stop_name(v)})" for k, v in profile["places"].items())
            out.text = f"Welcome back! Your saved places are {saved}. Where would you like to go?"
            out.suggestions = [f"take me {k}" for k in profile["places"]]
            out.memory_events.append("greeted returning user with saved places")
        else:
            out.text = R.greeting()

    def _on_help(self, nlu, state, profile, out):
        out.text = R.help_text()

    def _on_reset(self, nlu, state, profile, out):
        state.trip = TripSlots()
        state.last_options, state.last_departures, state.trip_answered = [], {}, False
        self._clear_pending(state)
        out.text = "Okay, I've cleared the current trip. Your saved places and preferences are kept. Where to?"

    def _on_goodbye(self, nlu, state, profile, out):
        out.text = "You're welcome. Have a good journey!"

    def _on_out_of_scope(self, nlu, state, profile, out):
        out.text = R.out_of_scope()

    def _on_unknown(self, nlu, state, profile, out):
        if state.pending_slot == "origin":
            out.text = "Sorry, I didn't catch that. " + R.ask_origin(profile["places"], self.net)
        elif state.pending_slot == "destination":
            out.text = "Sorry, I didn't catch that. " + R.ask_destination()
        else:
            out.text = R.unknown()
