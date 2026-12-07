"""Owner: Member 4 - memory store: session state, profile memory, trip history (L5)."""
import tempfile
import unittest
from pathlib import Path

from helpers import make_bot
from transit_helper.memory.state import DialogueState
from transit_helper.memory.store import MemoryStore


class MemoryStoreTests(unittest.TestCase):
    def test_state_round_trip(self):
        store = MemoryStore(":memory:")
        st = DialogueState("s1", "u1")
        st.trip.origin_id, st.pending_slot = "AIR", "destination"
        store.save_state(st)
        loaded = store.load_state("s1", "u1")
        self.assertEqual(loaded.trip.origin_id, "AIR")
        self.assertEqual(loaded.pending_slot, "destination")

    def test_profile_persists_across_process_restart(self):
        db = Path(tempfile.mkdtemp()) / "m.db"
        MemoryStore(db).save_place("u1", "home", "GRN")
        MemoryStore(db).set_prefs("u1", accessible=True)
        again = MemoryStore(db).get_profile("u1")
        self.assertEqual(again["places"]["home"], "GRN")
        self.assertTrue(again["prefs"]["accessible"])

    def test_forget_removes_only_target(self):
        store = MemoryStore(":memory:")
        store.save_place("u1", "home", "GRN")
        store.save_place("u1", "work", "TEC")
        store.forget("u1", "home")
        self.assertEqual(store.get_profile("u1")["places"], {"work": "TEC"})

    def test_history_window(self):
        store = MemoryStore(":memory:")
        for i in range(10):
            store.add_turn("s1", "user", f"m{i}")
        self.assertEqual([t["text"] for t in store.recent_turns("s1", 3)], ["m7", "m8", "m9"])


class MemoryBehaviourTests(unittest.TestCase):
    def test_saved_place_used_in_new_session(self):
        bot = make_bot()
        bot.handle("asha", "s1", "save Green Park as my home")
        r = bot.handle("asha", "s2", "take me to Tech Park from home")
        self.assertIn("Green Park", r["text"])
        self.assertTrue(any("used saved place home" in e for e in r["memory_events"]))

    def test_standing_preference_applied_later(self):
        bot = make_bot()
        bot.handle("asha", "s1", "I always need step-free routes")
        r = bot.handle("asha", "s2", "from Bus Terminus to City Hospital")
        self.assertTrue(r["tool_calls"][-1]["args"]["accessible"])
        self.assertIn("saved step-free preference", r["text"])

    def test_users_are_isolated(self):
        bot = make_bot()
        bot.handle("asha", "s1", "save Green Park as my home")
        r = bot.handle("ravi", "s9", "take me home")
        self.assertIn("haven't saved a home", r["text"])

    def test_unknown_label_answer_is_saved(self):
        bot = make_bot()
        bot.handle("asha", "s1", "take me home from Airport")
        r = bot.handle("asha", "s1", "Lake View")
        self.assertIn("Saved Lake View as your home", r["text"])
        self.assertEqual(bot.store.get_profile("asha")["places"]["home"], "LAK")

    def test_repeat_last_trip_uses_history(self):
        bot = make_bot()
        bot.handle("asha", "s1", "from Harbour to Stadium")
        r = bot.handle("asha", "s2", "repeat my last trip")
        self.assertIn("Harbour to Stadium", r["text"])


if __name__ == "__main__":
    unittest.main()
