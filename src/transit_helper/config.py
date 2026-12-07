"""Application settings, loaded from environment variables or a local .env file.

No third-party dependency is needed: a minimal .env parser is included so the
project stays reproducible with only the Python standard library.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_dotenv(path: Path | None = None) -> None:
    """Load KEY=VALUE lines from .env into os.environ (existing values win)."""
    env_path = path or PROJECT_ROOT / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_model: str
    nlu_mode: str            # "auto" | "gemini" | "rules"
    llm_timeout_s: float
    db_path: Path
    network_path: Path
    log_dir: Path
    max_input_chars: int
    history_turns: int

    @property
    def gemini_enabled(self) -> bool:
        if self.nlu_mode == "rules":
            return False
        return bool(self.gemini_api_key) and not self.gemini_api_key.startswith("your-")


def get_settings(**overrides) -> Settings:
    load_dotenv()
    values = dict(
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        nlu_mode=os.getenv("NLU_MODE", "auto").lower(),
        llm_timeout_s=float(os.getenv("LLM_TIMEOUT_S", "10")),
        db_path=Path(os.getenv("DB_PATH", PROJECT_ROOT / "data" / "runtime" / "memory.db")),
        network_path=Path(os.getenv("NETWORK_PATH", PROJECT_ROOT / "data" / "network.json")),
        log_dir=Path(os.getenv("LOG_DIR", PROJECT_ROOT / "logs")),
        max_input_chars=int(os.getenv("MAX_INPUT_CHARS", "500")),
        history_turns=int(os.getenv("HISTORY_TURNS", "6")),
    )
    values.update(overrides)
    return Settings(**values)
