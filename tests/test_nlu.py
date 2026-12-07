"""Owner: Member 2 - preprocessing, rule NLU, Gemini NLU and fallback router."""
import unittest
from datetime import date, datetime

from helpers import MONDAY_0830, network
from transit_helper.config import get_settings
from transit_helper.nlu import timeparse
from transit_helper.nlu.gemini import GeminiError, GeminiNLU
from transit_helper.nlu.router import NLURouter
from transit_helper.nlu.rules import RuleNLU
from transit_helper.nlu.schema import validate_nlu
from transit_helper.preprocessing import preprocess


class PreprocessTests(unittest.TestCase):
    def test_cases(self):
        self.assertEqual(preprocess("  hi\tthere \n").text, "hi there")
        self.assertEqual(preprocess("").error, "empty")
        self.assertEqual(preprocess("a" * 501).error, "too_long")
        self.assertEqual(preprocess("???!!!").error, "no_letters")


class TimeParseTests(unittest.TestCase):
    def test_times(self):
        self.assertEqual(timeparse.extract_time("leave at 6 pm")["time"], "18:00")
        self.assertEqual(timeparse.extract_time("reach by 9:30 am")["time_type"], "arrive")
        self.assertEqual(timeparse.extract_time("at 21:15")["time"], "21:15")
        self.assertEqual(timeparse.extract_time("at 5")["time"], "17:00")
        self.assertIsNone(timeparse.extract_time("take bus 10 to market"))
        self.assertEqual(timeparse.extract_time("in 20 minutes", MONDAY_0830)["time"], "08:50")

    def test_dates(self):
        today = date(2026, 12, 7)  # Monday
        self.assertEqual(timeparse.resolve_date("tomorrow", today), "2026-12-08")
        self.assertEqual(timeparse.resolve_date("sunday", today), "2026-12-13")
        self.assertEqual(timeparse.resolve_date("monday", today), "2026-12-07")
        self.assertEqual(timeparse.resolve_date("next monday", today), "2026-12-14")


class RuleNLUTests(unittest.TestCase):
    def setUp(self):
        self.nlu = RuleNLU(network())

    def p(self, text, ctx=None):
        return self.nlu.parse(text, ctx or {}, MONDAY_0830)

    def test_full_request(self):
        r = self.p("I must reach Airport by 9:30 am tomorrow from University Gate, metro only")
        self.assertEqual((r.intent, r.origin, r.destination, r.time, r.time_type, r.date, r.modes),
                         ("plan_trip", "University Gate", "Airport", "09:30", "arrive", "tomorrow", ["metro"]))

    def test_typos_are_corrected(self):
        r = self.p("from airprot to stadum")
        self.assertEqual((r.origin, r.destination), ("Airport", "Stadium"))

    def test_verbs_and_articles_before_stop(self):
        r = self.p("I would like to head over to the hospital later today")
        self.assertEqual(r.destination, "City Hospital")

    def test_unknown_place_is_captured(self):
        self.assertEqual(self.p("take me to Gotham Tower").destination, "gotham tower")

    def test_context_dependent_modify(self):
        ctx = {"trip": {"origin_id": "AIR", "destination_id": "HOS"}, "has_options": 2}
        self.assertEqual(self.p("what about Sunday?", ctx).intent, "modify_trip")
        self.assertEqual(self.p("option 2", ctx).option_index, 2)

    def test_pending_slot_answer(self):
        r = self.p("Airport", {"pending_slot": "origin"})
        self.assertEqual((r.intent, r.place), ("provide_info", "Airport"))

    def test_memory_intents(self):
        self.assertEqual(self.p("save Green Park as my home").place_label, "home")
        self.assertEqual(self.p("I use a wheelchair, always step-free").intent, "set_preference")
        self.assertEqual(self.p("forget my work").forget_target, "work")
        self.assertEqual(self.p("what do you remember about me?").intent, "recall_memory")

    def test_out_of_scope(self):
        for t in ("book me a cab", "what's the weather", "where is the bus now"):
            self.assertEqual(self.p(t).intent, "out_of_scope", t)


class SchemaTests(unittest.TestCase):
    def test_bad_llm_values_are_dropped(self):
        r = validate_nlu({"intent": "plan_trip", "time": "6pm", "modes": ["metro", "rocket"],
                          "preference": "scenic", "accessible": "yes", "hack": 1}, "gemini")
        self.assertEqual(r.time, "18:00")
        self.assertEqual(r.modes, ["metro"])
        self.assertIsNone(r.preference)
        self.assertIsNone(r.accessible)

    def test_invalid_intent_rejected(self):
        with self.assertRaises(ValueError):
            validate_nlu({"intent": "drop_tables"}, "gemini")


class GeminiTests(unittest.TestCase):
    """The Gemini HTTP call is replaced by a fake transport (no network, no key)."""

    def make(self, payload=None, exc=None):
        def transport(url, body, headers):
            self.sent = (url, body, headers)
            if exc:
                raise exc
            return payload
        return GeminiNLU("test-key", "gemini-2.5-flash", network(), transport=transport)

    def test_parses_model_json(self):
        g = self.make({"candidates": [{"content": {"parts": [{"text":
            '{"intent":"plan_trip","origin":"Airport","destination":"Harbour","time":"18:00"}'}]}}]})
        r = g.parse("airport to harbour at 6", {}, [], MONDAY_0830)
        self.assertEqual((r.source, r.origin, r.destination, r.time), ("gemini", "Airport", "Harbour", "18:00"))
        self.assertEqual(self.sent[2]["x-goog-api-key"], "test-key")
        self.assertEqual(self.sent[1]["generationConfig"]["responseMimeType"], "application/json")

    def test_non_json_raises(self):
        g = self.make({"candidates": [{"content": {"parts": [{"text": "Sure! Here is your route"}]}}]})
        with self.assertRaises(GeminiError):
            g.parse("hi", {}, [], MONDAY_0830)

    def test_router_falls_back_to_rules(self):
        g = self.make(exc=GeminiError("HTTP 503: unavailable"))
        router = NLURouter(network(), get_settings(nlu_mode="auto", gemini_api_key="x"), gemini=g)
        r, meta = router.parse("from Airport to Stadium", {}, [], MONDAY_0830)
        self.assertEqual(r.source, "rules_fallback")
        self.assertEqual((r.origin, r.destination), ("Airport", "Stadium"))
        self.assertIn("503", meta["fallback_reason"])


if __name__ == "__main__":
    unittest.main()
