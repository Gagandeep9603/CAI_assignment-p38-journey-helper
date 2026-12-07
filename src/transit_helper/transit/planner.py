"""Journey planner over the synthetic timetable.

Algorithm (kept deliberately transparent so it can be explained in the demo):
1. Enumerate line sequences from origin to destination with at most
   MAX_TRANSFERS changes (depth-first search over lines that share a stop).
2. Simulate each candidate on the timetable: catch the next departure of every
   leg, adding a transfer buffer when changing lines.
3. Filter by mode and step-free constraints, rank by the user's preference
   and return the best distinct options.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from .network import TransitNetwork, min_to_hhmm

MAX_TRANSFERS = 2
PREFERENCES = ("fastest", "fewest_transfers", "cheapest")
MODES = ("metro", "bus")


@dataclass
class Leg:
    line_id: str
    line_name: str
    mode: str
    board_id: str
    board_name: str
    alight_id: str
    alight_name: str
    towards: str
    depart: str
    arrive: str
    n_stops: int
    fare: int


@dataclass
class Journey:
    legs: list
    depart: str
    arrive: str
    duration_min: int
    transfers: int
    fare: int

    def to_dict(self) -> dict:
        return {
            "legs": [asdict(leg) for leg in self.legs],
            "depart": self.depart, "arrive": self.arrive,
            "duration_min": self.duration_min, "transfers": self.transfers, "fare": self.fare,
        }

    @property
    def signature(self) -> tuple:
        return tuple((leg.line_id, leg.board_id, leg.alight_id) for leg in self.legs)


class JourneyPlanner:
    def __init__(self, network: TransitNetwork):
        self.net = network

    # ---------- step 1: candidate line sequences ----------
    def candidate_paths(self, origin: str, destination: str) -> list[list[tuple]]:
        """Each path is a list of (line_id, board_stop, alight_stop)."""
        results: list[list[tuple]] = []

        def dfs(stop: str, used_lines: set, path: list):
            for line in self.net.lines_at(stop):
                if line.id in used_lines:
                    continue
                if destination in line.index and destination != stop:
                    results.append(path + [(line.id, stop, destination)])
                if len(path) >= MAX_TRANSFERS:
                    continue
                for transfer in line.stop_ids:
                    if transfer in (stop, destination):
                        continue
                    others = [l for l in self.net.lines_at(transfer) if l.id not in used_lines | {line.id}]
                    if others:
                        dfs(transfer, used_lines | {line.id}, path + [(line.id, stop, transfer)])

        dfs(origin, set(), [])
        # remove paths that revisit a stop (pointless loops)
        clean = []
        for p in results:
            visited = [p[0][1]] + [leg[2] for leg in p]
            if len(set(visited)) == len(visited):
                clean.append(p)
        return clean

    # ---------- step 2: timetable simulation ----------
    def simulate(self, path: list[tuple], start_min: int, day_type: str) -> Journey | None:
        legs, current, first_depart = [], start_min, None
        for i, (line_id, board, alight) in enumerate(path):
            line = self.net.lines[line_id]
            direction = line.direction(board, alight)
            ready = current + (self.net.transfer_buffer if i > 0 else 0)
            dep = line.next_departure(board, direction, day_type, ready)
            if dep is None:
                return None
            arr = dep + line.ride_minutes(board, alight)
            n = line.stops_between(board, alight)
            legs.append(Leg(
                line_id=line.id, line_name=line.name, mode=line.mode,
                board_id=board, board_name=self.net.stop_name(board),
                alight_id=alight, alight_name=self.net.stop_name(alight),
                towards=self.net.stop_name(line.terminal_name_id(direction)),
                depart=min_to_hhmm(dep), arrive=min_to_hhmm(arr), n_stops=n,
                fare=self.net.fare(line.mode, n),
            ))
            first_depart = dep if first_depart is None else first_depart
            current = arr
        return Journey(legs=legs, depart=legs[0].depart, arrive=legs[-1].arrive,
                       duration_min=current - first_depart, transfers=len(legs) - 1,
                       fare=sum(leg.fare for leg in legs))

    def latest_for_arrival(self, path: list[tuple], arrive_by: int, day_type: str) -> Journey | None:
        """Latest departure on the first leg that still arrives by the deadline."""
        line_id, board, alight = path[0]
        line = self.net.lines[line_id]
        direction = line.direction(board, alight)
        for dep in reversed(line.departures_at(board, direction, day_type)):
            if dep > arrive_by:
                continue
            journey = self.simulate(path, dep, day_type)
            if journey and _to_min(journey.arrive) <= arrive_by:
                return journey
        return None

    # ---------- step 3: constraints and ranking ----------
    def _allowed(self, path: list[tuple], modes: list[str], accessible: bool) -> bool:
        for line_id, board, alight in path:
            line = self.net.lines[line_id]
            if line.mode not in modes:
                return False
            if accessible and not (self.net.stops[board].step_free and self.net.stops[alight].step_free):
                return False
        return True

    def plan(self, origin: str, destination: str, day_type: str, time_min: int,
             time_type: str = "depart", preference: str = "fastest",
             modes: list[str] | None = None, accessible: bool = False, max_options: int = 3) -> dict:
        modes = list(modes or MODES)
        if origin == destination:
            return {"status": "same_stop", "options": []}
        paths = self.candidate_paths(origin, destination)
        if not paths:
            return {"status": "no_route", "reason": "no_connection", "options": []}
        allowed = [p for p in paths if self._allowed(p, modes, accessible)]
        if not allowed:
            mode_ok = any(self._allowed(p, modes, False) for p in paths)
            reason = "no_accessible_route" if (accessible and mode_ok) else "no_mode_route"
            return {"status": "no_route", "reason": reason, "options": []}

        journeys = []
        for p in allowed:
            j = (self.latest_for_arrival(p, time_min, day_type) if time_type == "arrive"
                 else self.simulate(p, time_min, day_type))
            if j:
                journeys.append(j)
        if not journeys:
            first = self.net.first_service(origin, day_type)
            return {"status": "no_route", "reason": "no_service_time", "options": [],
                    "first_service_today": min_to_hhmm(first) if first is not None else None}

        journeys.sort(key=lambda j: _rank_key(j, preference, time_type))
        journeys = [j for j in journeys if not any(_dominates(o, j) for o in journeys if o is not j)]
        best = journeys[0]
        unique, seen = [], set()
        for j in journeys:
            # drop long detours: keep options reasonably close to the best one
            if j is not best and j.duration_min > best.duration_min * 1.6 + 10:
                continue
            if j.signature not in seen:
                seen.add(j.signature)
                unique.append(j)
        return {"status": "ok", "options": [j.to_dict() for j in unique[:max_options]]}


def _to_min(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def _dominates(a: Journey, b: Journey) -> bool:
    """a is at least as good as b on every criterion and strictly better on one."""
    ge = (_to_min(a.depart) >= _to_min(b.depart) and _to_min(a.arrive) <= _to_min(b.arrive)
          and a.transfers <= b.transfers and a.fare <= b.fare)
    gt = (_to_min(a.depart) > _to_min(b.depart) or _to_min(a.arrive) < _to_min(b.arrive)
          or a.transfers < b.transfers or a.fare < b.fare)
    return ge and gt and a.signature != b.signature


def _rank_key(j: Journey, preference: str, time_type: str):
    arrive, depart = _to_min(j.arrive), _to_min(j.depart)
    # In arrive-by mode, "fastest" means the latest departure (least waiting).
    timing = -depart if time_type == "arrive" else arrive
    if preference == "fewest_transfers":
        return (j.transfers, timing, j.duration_min)
    if preference == "cheapest":
        return (j.fare, timing, j.transfers)
    return (timing, j.duration_min, j.transfers)
