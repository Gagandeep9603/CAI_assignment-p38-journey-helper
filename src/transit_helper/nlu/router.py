"""Chooses the NLU engine for each turn and falls back safely on failure."""
from __future__ import annotations

from datetime import datetime

from .gemini import GeminiError, GeminiNLU
from .rules import RuleNLU
from .schema import NLUResult


class NLURouter:
    def __init__(self, network, settings=None, gemini: GeminiNLU | None = None):
        self.rules = RuleNLU(network)
        self.gemini = gemini
        if self.gemini is None and settings is not None and settings.gemini_enabled:
            self.gemini = GeminiNLU(settings.gemini_api_key, settings.gemini_model, network,
                                    settings.llm_timeout_s)
        self.forced_rules = settings is not None and settings.nlu_mode == "rules"

    @property
    def mode(self) -> str:
        return "gemini+rules-fallback" if (self.gemini and not self.forced_rules) else "rules"

    def parse(self, text: str, ctx: dict, history: list[dict], now: datetime) -> tuple[NLUResult, dict]:
        meta = {"engine": self.mode}
        if self.gemini and not self.forced_rules:
            try:
                result = self.gemini.parse(text, ctx, history, now)
                meta["llm_latency_ms"] = round(self.gemini.last_latency_ms, 1)
                return result, meta
            except GeminiError as exc:
                meta["fallback_reason"] = str(exc)[:200]
                result = self.rules.parse(text, ctx, now)
                result.source = "rules_fallback"
                return result, meta
        return self.rules.parse(text, ctx, now), meta
