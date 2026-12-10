"""
Persistent Memory Store for Be Ba AI (SQLite-backed, local-first, 0600 permissions).
Includes conversation history, user facts, security events, and continuous learning knowledge.
"""

from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional


class MemoryStore:
    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path) if db_path else Path("/tmp/beba_memory.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    locale TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS facts (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_ts REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS security_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts REAL NOT NULL,
                    severity TEXT NOT NULL,
                    pid INTEGER,
                    user_name TEXT,
                    message TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS knowledge_base (
                    topic TEXT PRIMARY KEY,
                    insight TEXT NOT NULL,
                    confidence REAL NOT NULL DEFAULT 1.0,
                    hit_count INTEGER NOT NULL DEFAULT 1,
                    updated_ts REAL NOT NULL
                );
                """
            )
        try:
            os.chmod(self.db_path, 0o600)
        except OSError:
            pass

    def add_message(self, role: str, content: str, locale: str = "en_US") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO conversations (ts, role, content, locale) VALUES (?, ?, ?, ?)",
                (time.time(), role, content, locale),
            )

    def recent_messages(self, limit: int = 10) -> List[Dict[str, str]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT role, content FROM conversations ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    def remember_fact(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO facts (key, value, updated_ts) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_ts=excluded.updated_ts
                """,
                (key, value, time.time()),
            )

    def get_fact(self, key: str) -> Optional[str]:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM facts WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else None

    def record_security_event(
        self, severity: str, message: str, pid: int = 0, user_name: str = ""
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO security_events (ts, severity, pid, user_name, message) VALUES (?, ?, ?, ?, ?)",
                (time.time(), severity, pid, user_name, message),
            )

    def recent_security_events(self, limit: int = 20) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT ts, severity, pid, user_name, message FROM security_events ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def upsert_knowledge(self, topic: str, insight: str, confidence: float = 0.8) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO knowledge_base (topic, insight, confidence, hit_count, updated_ts)
                VALUES (?, ?, ?, 1, ?)
                ON CONFLICT(topic) DO UPDATE SET
                    insight=excluded.insight,
                    confidence=MIN(1.0, (knowledge_base.confidence + excluded.confidence) / 2.0 + 0.05),
                    hit_count=knowledge_base.hit_count + 1,
                    updated_ts=excluded.updated_ts
                """,
                (topic, insight, confidence, time.time()),
            )

    def recall_knowledge(self, limit: int = 5) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT topic, insight, confidence, hit_count FROM knowledge_base ORDER BY confidence DESC, hit_count DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]
