"""SQLite persistence for all three memory types.

* sessions      - working memory (DialogueState JSON) per session
* turns         - conversation history (used as LLM context window)
* profiles      - long-term user memory: saved places + standing preferences
* trip_history  - episodic memory of trips the user planned
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from .state import DialogueState

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, state_json TEXT NOT NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS turns (
    id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, role TEXT NOT NULL,
    text TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS profiles (
    user_id TEXT PRIMARY KEY, places_json TEXT NOT NULL DEFAULT '{}',
    prefs_json TEXT NOT NULL DEFAULT '{}', updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS trip_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, origin_id TEXT NOT NULL,
    destination_id TEXT NOT NULL, time_type TEXT, time TEXT, preference TEXT,
    created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_turns_session ON turns(session_id, id);
CREATE INDEX IF NOT EXISTS idx_trips_user ON trip_history(user_id, id);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


class MemoryStore:
    def __init__(self, db_path: Path | str):
        if str(db_path) != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._conn.commit()

    def _exec(self, sql: str, params=()):
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def _query(self, sql: str, params=()):
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    # ---------- working memory ----------
    def load_state(self, session_id: str, user_id: str) -> DialogueState:
        rows = self._query("SELECT state_json FROM sessions WHERE session_id=?", (session_id,))
        if rows:
            return DialogueState.from_dict(json.loads(rows[0]["state_json"]))
        return DialogueState(session_id=session_id, user_id=user_id)

    def save_state(self, state: DialogueState) -> None:
        now = _now()
        self._exec(
            """INSERT INTO sessions(session_id, user_id, state_json, created_at, updated_at)
               VALUES(?,?,?,?,?) ON CONFLICT(session_id) DO UPDATE SET
               state_json=excluded.state_json, updated_at=excluded.updated_at""",
            (state.session_id, state.user_id, json.dumps(state.to_dict()), now, now))

    def delete_session(self, session_id: str) -> None:
        self._exec("DELETE FROM sessions WHERE session_id=?", (session_id,))

    # ---------- conversation history ----------
    def add_turn(self, session_id: str, role: str, text: str) -> None:
        self._exec("INSERT INTO turns(session_id, role, text, created_at) VALUES(?,?,?,?)",
                   (session_id, role, text, _now()))

    def recent_turns(self, session_id: str, limit: int = 6) -> list[dict]:
        rows = self._query("SELECT role, text FROM turns WHERE session_id=? ORDER BY id DESC LIMIT ?",
                           (session_id, limit))
        return [dict(r) for r in reversed(rows)]

    # ---------- long-term profile ----------
    def get_profile(self, user_id: str) -> dict:
        rows = self._query("SELECT places_json, prefs_json FROM profiles WHERE user_id=?", (user_id,))
        if not rows:
            return {"places": {}, "prefs": {}}
        return {"places": json.loads(rows[0]["places_json"]), "prefs": json.loads(rows[0]["prefs_json"])}

    def _save_profile(self, user_id: str, profile: dict) -> None:
        self._exec(
            """INSERT INTO profiles(user_id, places_json, prefs_json, updated_at) VALUES(?,?,?,?)
               ON CONFLICT(user_id) DO UPDATE SET places_json=excluded.places_json,
               prefs_json=excluded.prefs_json, updated_at=excluded.updated_at""",
            (user_id, json.dumps(profile["places"]), json.dumps(profile["prefs"]), _now()))

    def save_place(self, user_id: str, label: str, stop_id: str) -> dict:
        profile = self.get_profile(user_id)
        profile["places"][label] = stop_id
        self._save_profile(user_id, profile)
        return profile

    def set_prefs(self, user_id: str, **prefs) -> dict:
        profile = self.get_profile(user_id)
        for key, value in prefs.items():
            if value is not None:
                profile["prefs"][key] = value
        self._save_profile(user_id, profile)
        return profile

    def forget(self, user_id: str, what: str) -> dict:
        profile = self.get_profile(user_id)
        if what in ("all", "everything"):
            profile = {"places": {}, "prefs": {}}
            self._exec("DELETE FROM trip_history WHERE user_id=?", (user_id,))
        elif what == "preferences":
            profile["prefs"] = {}
        else:
            profile["places"].pop(what, None)
        self._save_profile(user_id, profile)
        return profile

    # ---------- episodic trip history ----------
    def add_trip(self, user_id: str, trip: dict) -> None:
        self._exec(
            """INSERT INTO trip_history(user_id, origin_id, destination_id, time_type, time,
               preference, created_at) VALUES(?,?,?,?,?,?,?)""",
            (user_id, trip["origin_id"], trip["destination_id"], trip.get("time_type"),
             trip.get("time"), trip.get("preference"), _now()))

    def last_trip(self, user_id: str) -> dict | None:
        rows = self._query("SELECT * FROM trip_history WHERE user_id=? ORDER BY id DESC LIMIT 1", (user_id,))
        return dict(rows[0]) if rows else None

    def trip_count(self, user_id: str) -> int:
        return self._query("SELECT COUNT(*) AS n FROM trip_history WHERE user_id=?", (user_id,))[0]["n"]
