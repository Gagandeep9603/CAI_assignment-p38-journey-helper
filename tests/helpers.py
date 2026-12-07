"""Shared test fixtures: an isolated bot with a fixed clock and in-memory database."""
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from transit_helper.clock import FixedClock  # noqa: E402
from transit_helper.config import get_settings  # noqa: E402
from transit_helper.dialogue.orchestrator import Orchestrator  # noqa: E402
from transit_helper.memory.store import MemoryStore  # noqa: E402
from transit_helper.transit.network import TransitNetwork  # noqa: E402

NETWORK = ROOT / "data" / "network.json"
MONDAY_0830 = datetime(2026, 12, 7, 8, 30)


def make_bot(now=MONDAY_0830, nlu=None, store=None):
    tmp = Path(tempfile.mkdtemp())
    settings = get_settings(nlu_mode="rules", gemini_api_key="", db_path=Path(":memory:"),
                            log_dir=tmp, network_path=NETWORK)
    return Orchestrator(settings=settings, clock=FixedClock(now),
                        store=store or MemoryStore(":memory:"), nlu=nlu)


def network():
    return TransitNetwork(NETWORK)
