"""Input preprocessing and validation (first stage of every turn)."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass
class PreprocessResult:
    ok: bool
    text: str
    error: str | None = None   # empty | too_long | no_letters


def preprocess(raw: str, max_chars: int = 500) -> PreprocessResult:
    if raw is None or not isinstance(raw, str):
        return PreprocessResult(False, "", "empty")
    text = unicodedata.normalize("NFKC", raw)
    text = CONTROL_CHARS.sub(" ", text)
    text = " ".join(text.split())
    if not text:
        return PreprocessResult(False, "", "empty")
    if len(text) > max_chars:
        return PreprocessResult(False, text[:max_chars], "too_long")
    if not re.search(r"[A-Za-z0-9]", text):
        return PreprocessResult(False, text, "no_letters")
    return PreprocessResult(True, text)
