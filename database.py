"""SQLite persistence for the AI Council.

Replaces the former MongoDB layer — single file, no server, standard library.
Stores per-model persona prompts (overrides on top of models_config defaults)
and discussion history. JSON columns hold the semi-structured bits
(active_models list, per-round responses).
"""

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone

DB_PATH = os.getenv("DATABASE_PATH", os.path.join(os.path.dirname(__file__), "ai_council.db"))


def _now():
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, path=DB_PATH):
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        with self._lock, self.conn:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS models (
                    name          TEXT PRIMARY KEY,
                    provider      TEXT,
                    model_id      TEXT,
                    avatar        TEXT,
                    system_prompt TEXT,
                    is_active     INTEGER DEFAULT 1,
                    updated_at    TEXT
                );
                CREATE TABLE IF NOT EXISTS discussions (
                    discussion_id TEXT PRIMARY KEY,
                    topic         TEXT,
                    active_models TEXT,   -- JSON list
                    results       TEXT,   -- JSON list of {name: response}
                    status        TEXT,
                    created_at    TEXT,
                    updated_at    TEXT
                );
                """
            )

    # --- models ------------------------------------------------------------
    def get_all_models(self):
        rows = self.conn.execute("SELECT * FROM models").fetchall()
        return [dict(r) for r in rows]

    def get_model(self, name):
        row = self.conn.execute("SELECT * FROM models WHERE name = ?", (name,)).fetchone()
        return dict(row) if row else None

    def upsert_model(self, name, fields):
        existing = self.get_model(name) or {}
        merged = {**existing, **fields, "name": name, "updated_at": _now()}
        with self._lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO models (name, provider, model_id, avatar, system_prompt, is_active, updated_at)
                VALUES (:name, :provider, :model_id, :avatar, :system_prompt, :is_active, :updated_at)
                ON CONFLICT(name) DO UPDATE SET
                    provider=excluded.provider,
                    model_id=excluded.model_id,
                    avatar=excluded.avatar,
                    system_prompt=excluded.system_prompt,
                    is_active=excluded.is_active,
                    updated_at=excluded.updated_at
                """,
                {
                    "name": name,
                    "provider": merged.get("provider"),
                    "model_id": merged.get("model_id"),
                    "avatar": merged.get("avatar"),
                    "system_prompt": merged.get("system_prompt"),
                    "is_active": int(merged.get("is_active", 1)),
                    "updated_at": merged["updated_at"],
                },
            )

    def set_prompt(self, name, prompt):
        with self._lock, self.conn:
            self.conn.execute(
                "UPDATE models SET system_prompt = ?, updated_at = ? WHERE name = ?",
                (prompt, _now(), name),
            )

    def get_prompts(self):
        return {r["name"]: r["system_prompt"] for r in self.get_all_models()}

    # --- discussions -------------------------------------------------------
    def create_discussion(self, discussion_id, topic, active_models):
        now = _now()
        with self._lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO discussions (discussion_id, topic, active_models, results, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (discussion_id, topic, json.dumps(active_models), json.dumps([]),
                 "in_progress", now, now),
            )

    def get_discussion(self, discussion_id):
        row = self.conn.execute(
            "SELECT * FROM discussions WHERE discussion_id = ?", (discussion_id,)
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["active_models"] = json.loads(d["active_models"])
        d["results"] = json.loads(d["results"])
        return d

    def get_all_discussions(self):
        rows = self.conn.execute(
            "SELECT * FROM discussions ORDER BY created_at DESC"
        ).fetchall()
        out = []
        for row in rows:
            d = dict(row)
            d["active_models"] = json.loads(d["active_models"])
            d["results"] = json.loads(d["results"])
            out.append(d)
        return out

    def add_round(self, discussion_id, responses):
        """Append one round ({name: response}) to a discussion's results."""
        discussion = self.get_discussion(discussion_id)
        if not discussion:
            return
        results = discussion["results"] + [responses]
        with self._lock, self.conn:
            self.conn.execute(
                "UPDATE discussions SET results = ?, updated_at = ? WHERE discussion_id = ?",
                (json.dumps(results), _now(), discussion_id),
            )

    def update_status(self, discussion_id, status):
        with self._lock, self.conn:
            self.conn.execute(
                "UPDATE discussions SET status = ?, updated_at = ? WHERE discussion_id = ?",
                (status, _now(), discussion_id),
            )


# Global database instance
db = Database()
