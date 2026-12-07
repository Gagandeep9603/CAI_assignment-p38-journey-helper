"""Structured JSON-lines turn logging (runtime evidence for the report)."""
from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path


class TurnLogger:
    def __init__(self, log_dir: Path, filename: str = "turns.jsonl"):
        self.path = Path(log_dir) / filename
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def log(self, record: dict) -> None:
        record = {"logged_at": datetime.now().isoformat(timespec="seconds"), **record}
        line = json.dumps(record, ensure_ascii=False, default=str)
        with self._lock, self.path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
