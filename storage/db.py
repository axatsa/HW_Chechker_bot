import asyncio
import json
from pathlib import Path
from typing import Any, Dict, Optional

import aiosqlite


class Database:
    """Асинхронная обертка над SQLite для FSM, пользователей и логов запросов."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._conn: Optional[aiosqlite.Connection] = None
        self._lock = asyncio.Lock()

    async def init(self) -> None:
        if self._conn is not None:
            return
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)

        self._conn = await aiosqlite.connect(self.db_path)
        self._conn.row_factory = aiosqlite.Row
        await self._conn.execute("PRAGMA journal_mode=WAL;")
        await self._conn.execute("PRAGMA synchronous=NORMAL;")

        await self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                first_seen_at TEXT NOT NULL DEFAULT (datetime('now')),
                last_seen_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS requests_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                subject TEXT NOT NULL,
                mode_type TEXT NOT NULL,
                has_images INTEGER NOT NULL DEFAULT 0,
                success INTEGER NOT NULL,
                error_kind TEXT,
                model_name TEXT,
                duration_ms INTEGER,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS fsm_states (
                storage_key TEXT PRIMARY KEY,
                state TEXT,
                data TEXT NOT NULL DEFAULT '{}',
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS user_context (
                user_id INTEGER PRIMARY KEY,
                subject TEXT NOT NULL,
                mode_type TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL,
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            """
        )
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    def _require_conn(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("Database is not initialized. Call init() first.")
        return self._conn

    async def upsert_user(
        self,
        user_id: int,
        username: Optional[str],
        first_name: Optional[str],
    ) -> None:
        conn = self._require_conn()
        async with self._lock:
            await conn.execute(
                """
                INSERT INTO users (user_id, username, first_name)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username = excluded.username,
                    first_name = excluded.first_name,
                    last_seen_at = datetime('now')
                """,
                (user_id, username, first_name),
            )
            await conn.commit()

    async def log_request(
        self,
        user_id: int,
        subject: str,
        mode_type: str,
        has_images: bool,
        success: bool,
        error_kind: Optional[str] = None,
        model_name: Optional[str] = None,
        duration_ms: Optional[int] = None,
    ) -> None:
        conn = self._require_conn()
        async with self._lock:
            await conn.execute(
                """
                INSERT INTO requests_log (
                    user_id, subject, mode_type, has_images,
                    success, error_kind, model_name, duration_ms
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    subject,
                    mode_type,
                    int(has_images),
                    int(success),
                    error_kind,
                    model_name,
                    duration_ms,
                ),
            )
            await conn.commit()

    async def get_fsm_state(self, storage_key: str) -> Optional[str]:
        conn = self._require_conn()
        async with self._lock:
            async with conn.execute(
                "SELECT state FROM fsm_states WHERE storage_key = ?",
                (storage_key,),
            ) as cursor:
                row = await cursor.fetchone()
                return row["state"] if row else None

    async def set_fsm_state(self, storage_key: str, state: Optional[str]) -> None:
        conn = self._require_conn()
        async with self._lock:
            await conn.execute(
                """
                INSERT INTO fsm_states (storage_key, state, data)
                VALUES (?, ?, '{}')
                ON CONFLICT(storage_key) DO UPDATE SET
                    state = excluded.state,
                    updated_at = datetime('now')
                """,
                (storage_key, state),
            )
            await conn.commit()

    async def get_fsm_data(self, storage_key: str) -> Dict[str, Any]:
        conn = self._require_conn()
        async with self._lock:
            async with conn.execute(
                "SELECT data FROM fsm_states WHERE storage_key = ?",
                (storage_key,),
            ) as cursor:
                row = await cursor.fetchone()
                if not row or not row["data"]:
                    return {}
                return json.loads(row["data"])

    async def set_fsm_data(self, storage_key: str, data: Dict[str, Any]) -> None:
        conn = self._require_conn()
        payload = json.dumps(data, ensure_ascii=False)
        async with self._lock:
            await conn.execute(
                """
                INSERT INTO fsm_states (storage_key, state, data)
                VALUES (?, NULL, ?)
                ON CONFLICT(storage_key) DO UPDATE SET
                    data = excluded.data,
                    updated_at = datetime('now')
                """,
                (storage_key, payload),
            )
            await conn.commit()

    async def save_context(self, user_id: int, subject: str, mode_type: str, question: str, answer: str) -> None:
        conn = self._require_conn()
        async with self._lock:
            await conn.execute(
                """INSERT INTO user_context(user_id,subject,mode_type,question,answer)
                VALUES(?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET
                subject=excluded.subject, mode_type=excluded.mode_type,
                question=excluded.question, answer=excluded.answer, updated_at=datetime('now')""",
                (user_id, subject, mode_type, question[:12000], answer[:16000]),
            )
            await conn.commit()

    async def get_context(self, user_id: int) -> Optional[Dict[str, Any]]:
        conn = self._require_conn()
        async with self._lock:
            async with conn.execute("SELECT * FROM user_context WHERE user_id=?", (user_id,)) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def get_stats(self, since: str) -> Dict[str, Any]:
        conn = self._require_conn()
        async with self._lock:
            async with conn.execute(
                """SELECT COUNT(*) AS requests, SUM(success) AS successes,
                COUNT(DISTINCT user_id) AS users FROM requests_log WHERE created_at >= ?""",
                (since,),
            ) as cursor:
                row = await cursor.fetchone()
            async with conn.execute("SELECT COUNT(*) AS users FROM users") as cursor:
                total = await cursor.fetchone()
            return {"requests": row["requests"] or 0, "successes": row["successes"] or 0,
                    "active_users": row["users"] or 0, "total_users": total["users"] or 0}
