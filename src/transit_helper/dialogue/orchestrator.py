"""The agent loop (L1-L3) that runs once per user turn.

    perceive  -> preprocess + validate the raw input
    remember  -> load working memory (session state) and long-term profile
    understand-> NLU (Gemini or rules) with conversation context
    decide/act-> dialogue policy chooses and calls validated tools
    respond   -> controlled template response
    check     -> output validation
    persist   -> save updated state, history and a structured log record
"""
from __future__ import annotations

import time
import uuid

from ..clock import SystemClock
from ..config import get_settings
from ..logging_utils import TurnLogger
from ..memory.store import MemoryStore
from ..nlu.router import NLURouter
from ..preprocessing import preprocess
from ..transit.network import TransitNetwork
from ..transit.tools import ToolRegistry
from . import responses as R
from .policy import DialoguePolicy
from .validator import validate_text


class Orchestrator:
    def __init__(self, settings=None, clock=None, store=None, nlu=None, network=None, logger=None):
        self.settings = settings or get_settings()
        self.clock = clock or SystemClock()
        self.network = network or TransitNetwork(self.settings.network_path)
        self.registry = ToolRegistry(self.network)
        self.store = store or MemoryStore(self.settings.db_path)
        self.nlu = nlu or NLURouter(self.network, self.settings)
        self.logger = logger or TurnLogger(self.settings.log_dir)
        self.policy = DialoguePolicy(self.network, self.registry, self.store, self.clock)

    @staticmethod
    def new_session_id() -> str:
        return "s-" + uuid.uuid4().hex[:10]

    def handle(self, user_id: str, session_id: str, text: str) -> dict:
        started = time.perf_counter()
        user_id = (user_id or "guest").strip()[:40] or "guest"
        state = self.store.load_state(session_id, user_id)
        profile = self.store.get_profile(user_id)
        state.turn_count += 1
        state_before = state.summary()

        pre = preprocess(text, self.settings.max_input_chars)
        nlu_dict, meta, tool_calls, memory_events, problems = {}, {"engine": self.nlu.mode}, [], [], []
        options, departures, suggestions = [], None, []
        if not pre.ok:
            intent, source = "invalid_input", "preprocessing"
            reply = R.input_error(pre.error, self.settings.max_input_chars)
        else:
            ctx = state.summary()
            ctx["saved_labels"] = list(profile["places"].keys())
            history = self.store.recent_turns(session_id, self.settings.history_turns)
            nlu, meta = self.nlu.parse(pre.text, ctx, history, self.clock.now())
            nlu_dict, intent, source = nlu.to_dict(), nlu.intent, nlu.source
            try:
                outcome = self.policy.act(nlu, state, profile)
                reply = outcome.text
                tool_calls = [t.to_log() for t in outcome.tool_calls]
                options, departures, suggestions = outcome.options, outcome.departures, outcome.suggestions
                memory_events, problems = outcome.memory_events, outcome.validation_problems
            except Exception as exc:  # last line of defence: the conversation never crashes
                reply = R.tool_failure()
                problems = [f"policy_error: {type(exc).__name__}: {exc}"]

        text_problems = validate_text(reply, [self.settings.gemini_api_key])
        if text_problems:
            problems += text_problems
            reply = R.tool_failure()

        self.store.add_turn(session_id, "user", text if isinstance(text, str) else "")
        self.store.add_turn(session_id, "assistant", reply)
        self.store.save_state(state)
        latency = round((time.perf_counter() - started) * 1000, 1)

        record = {
            "session_id": session_id, "user_id": user_id, "turn": state.turn_count,
            "clock": self.clock.now().strftime("%Y-%m-%d %H:%M"), "user": text, "intent": intent,
            "nlu_source": source, "nlu": nlu_dict, "nlu_meta": meta, "tool_calls": tool_calls,
            "memory_events": memory_events, "state_before": state_before, "state_after": state.summary(),
            "validation_problems": problems, "assistant": reply, "latency_ms": latency,
        }
        self.logger.log(record)
        return {**record, "text": reply, "options": options, "departures": departures,
                "suggestions": suggestions}
