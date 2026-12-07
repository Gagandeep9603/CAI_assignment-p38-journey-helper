"""Owner: Member 3 - transit data, journey planner and tool registry (L4)."""
import unittest

from helpers import network
from transit_helper.transit.network import hhmm_to_min
from transit_helper.transit.tools import ToolRegistry

BASE = dict(date="2026-12-07", time="08:30", time_type="depart", preference="fastest",
            modes=["bus", "metro"], accessible=False)


class ToolRegistryTests(unittest.TestCase):
    def setUp(self):
        self.reg = ToolRegistry(network())

    def plan(self, **kw):
        args = {**BASE, **kw}
        return self.reg.call("plan_journey", args)

    def test_direct_route_departs_after_requested_time(self):
        r = self.plan(origin_id="AIR", destination_id="STA")
        self.assertTrue(r.ok)
        opt = r.data["options"][0]
        self.assertEqual(opt["transfers"], 0)
        self.assertGreaterEqual(hhmm_to_min(opt["depart"]), hhmm_to_min("08:30"))

    def test_transfer_route_is_consistent(self):
        opt = self.plan(origin_id="AIR", destination_id="HOS").data["options"][0]
        legs = opt["legs"]
        self.assertEqual(legs[0]["board_id"], "AIR")
        self.assertEqual(legs[-1]["alight_id"], "HOS")
        for a, b in zip(legs, legs[1:]):
            self.assertEqual(a["alight_id"], b["board_id"])
            self.assertGreaterEqual(hhmm_to_min(b["depart"]), hhmm_to_min(a["arrive"]) + 4)

    def test_arrive_by_meets_deadline(self):
        r = self.plan(origin_id="UNI", destination_id="AIR", time="09:30", time_type="arrive", modes=["metro"])
        for opt in r.data["options"]:
            self.assertLessEqual(hhmm_to_min(opt["arrive"]), hhmm_to_min("09:30"))
            self.assertTrue(all(leg["mode"] == "metro" for leg in opt["legs"]))

    def test_step_free_excludes_stairs_only_stops(self):
        stops = network().stops
        r = self.plan(origin_id="BUS", destination_id="HOS", accessible=True)
        for opt in r.data["options"]:
            for leg in opt["legs"]:
                self.assertTrue(stops[leg["board_id"]].step_free and stops[leg["alight_id"]].step_free)

    def test_no_accessible_route_reason(self):
        r = self.plan(origin_id="HIL", destination_id="AIR", accessible=True)
        self.assertEqual(r.data["status"], "no_route")
        self.assertEqual(r.data["reason"], "no_accessible_route")

    def test_late_night_has_no_service(self):
        r = self.plan(origin_id="HIL", destination_id="AIR", time="23:50")
        self.assertEqual(r.data["reason"], "no_service_time")
        self.assertEqual(r.data["first_service_today"], "06:00")

    def test_sunday_bus21_does_not_run(self):
        r = self.reg.call("next_departures", {"stop_id": "IND", "date": "2026-12-13", "time": "09:00"})
        self.assertEqual(r.data["status"], "no_departures")

    def test_fewest_transfers_ranking(self):
        r = self.plan(origin_id="GRN", destination_id="TEC", preference="fewest_transfers")
        transfers = [o["transfers"] for o in r.data["options"]]
        self.assertEqual(transfers, sorted(transfers))

    def test_validation_rejects_bad_arguments(self):
        for bad in ({"origin_id": "XXX", "destination_id": "AIR"}, {"origin_id": "AIR", "destination_id": "STA",
                                                                     "time": "25:00"},
                    {"origin_id": "AIR", "destination_id": "STA", "modes": ["rocket"]}):
            r = self.plan(**bad)
            self.assertFalse(r.ok)
            self.assertIn("invalid_arguments", r.error)

    def test_unknown_tool_is_not_allowed(self):
        r = self.reg.call("delete_database", {})
        self.assertFalse(r.ok)
        self.assertIn("allow-list", r.error)

    def test_resolve_stop_variants(self):
        net = network()
        self.assertEqual(net.resolve_stop("airprot")["stop_id"], "AIR")
        self.assertEqual(net.resolve_stop("park")["status"], "ambiguous")
        self.assertEqual(net.resolve_stop("gotham tower")["status"], "not_found")
        self.assertEqual(net.resolve_stop("bus stand")["stop_id"], "BUS")

    def test_next_departures_sorted_and_counted(self):
        r = self.reg.call("next_departures", {"stop_id": "CEN", "date": "2026-12-07", "time": "08:30", "count": 5})
        times = [d["time"] for d in r.data["departures"]]
        self.assertEqual(len(times), 5)
        self.assertEqual(times, sorted(times))


if __name__ == "__main__":
    unittest.main()
