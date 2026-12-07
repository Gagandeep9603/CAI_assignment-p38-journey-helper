"""Owner: Member 1 - orchestrator, policy, controlled responses and validation (L1-L3)."""
import unittest

from helpers import make_bot
from transit_helper.dialogue.validator import validate_options, validate_text
from helpers import network


class DialogueFlowTests(unittest.TestCase):
    def setUp(self):
        self.bot = make_bot()

    def say(self, text, user="asha", session="s1"):
        return self.bot.handle(user, session, text)

    def test_slot_filling_asks_for_missing_origin(self):
        r = self.say("I need to get to City Hospital")
        self.assertEqual(r["state_after"]["pending_slot"], "origin")
        r = self.say("Airport")
        self.assertTrue(r["options"])
        self.assertIn("Airport to City Hospital", r["text"])

    def test_context_carried_into_modifications(self):
        self.say("from Airport to City Hospital")
        r = self.say("what about at 6 pm?")
        args = r["tool_calls"][-1]["args"]
        self.assertEqual((args["origin_id"], args["destination_id"], args["time"]), ("AIR", "HOS", "18:00"))
        r = self.say("and on Sunday?")
        args = r["tool_calls"][-1]["args"]
        self.assertEqual((args["date"], args["time"]), ("2026-12-13", "18:00"))

    def test_departures_follow_up(self):
        first = self.say("next metro from Central Station")
        later = self.say("after that?")
        self.assertGreater(later["departures"]["departures"][0]["time"],
                           first["departures"]["departures"][-1]["time"])

    def test_ambiguous_stop_clarification(self):
        r = self.say("from park to Harbour")
        self.assertIn("Green Park or Tech Park", r["text"])
        r = self.say("Green Park")
        self.assertIn("Green Park to Harbour", r["text"])

    def test_out_of_scope_and_invalid_input(self):
        self.assertEqual(self.say("book me a cab")["intent"], "out_of_scope")
        self.assertEqual(self.say("")["intent"], "invalid_input")
        self.assertFalse(self.say("")["tool_calls"])

    def test_option_detail(self):
        self.say("from Airport to City Hospital")
        r = self.say("option 2")
        self.assertIn("step by step", r["text"])

    def test_validator_catches_inconsistent_journey(self):
        bad = [{"depart": "09:00", "arrive": "08:00", "legs": [
            {"line_id": "RED", "board_id": "AIR", "alight_id": "STA", "depart": "09:00", "arrive": "08:00"}]}]
        problems = validate_options(bad, network(), {"origin_id": "AIR", "destination_id": "STA",
                                                     "time_type": "depart", "time": "08:30"})
        self.assertTrue(any("arrives before it departs" in p for p in problems))
        self.assertTrue(validate_text("key=SECRET123456", ["SECRET123456"]))

    def test_logs_contain_tool_evidence(self):
        r = self.say("from Airport to Stadium")
        self.assertEqual([t["tool"] for t in r["tool_calls"]], ["resolve_stop", "resolve_stop", "plan_journey"])
        self.assertTrue(self.bot.logger.path.exists())


if __name__ == "__main__":
    unittest.main()
