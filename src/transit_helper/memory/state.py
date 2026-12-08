"""Dialogue state = short-term working memory for one conversation session."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class TripSlots:
    origin_id: str | None = None
    destination_id: str | None = None
    date: str | None = None            # ISO date
    time: str | None = None            # HH:MM
    time_type: str = "depart"          # depart | arrive
    preference: str | None = None      # fastest | fewest_transfers | cheapest
    modes: list | None = None          # subset of ["metro", "bus"]
    accessible: bool | None = None

    def clear(self) -> None:
        self.__init__()


@dataclass
class DialogueState:
    session_id: str
    user_id: str
    trip: TripSlots = field(default_factory=TripSlots)
    pending_slot: str | None = None            # slot we asked the user for
    pending_candidates: list = field(default_factory=list)  # for ambiguous stops
    pending_label: str | None = None           # saved-place label waiting for a stop
    last_options: list = field(default_factory=list)        # last journey options shown
    last_departures: dict = field(default_factory=dict)     # stop/line/date/last time shown
    last_intent: str | None = None
    trip_answered: bool = False                # a plan answer (or no-route answer) was given
    turn_count: int = 0
    notice_shown: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "DialogueState":
        data = dict(data)
        trip = TripSlots(**data.pop("trip", {}))
        return cls(trip=trip, **data)

    def summary(self) -> dict:
        """Compact view sent to the LLM as context and shown in the debug panel."""
        return {
            "trip": asdict(self.trip),
            "pending_slot": self.pending_slot,
            "pending_candidates": [c["name"] for c in self.pending_candidates],
            "pending_label": self.pending_label,
            "has_options": len(self.last_options),
            "last_departures_stop": self.last_departures.get("stop_name"),
            "last_intent": self.last_intent,
        }
