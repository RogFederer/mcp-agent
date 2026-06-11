"""SQLite 记忆存储 — 会话和消息的持久化读写。"""

from __future__ import annotations

import logging
from pathlib import Path

import aiosqlite

from .models import MessageRecord, SessionRecord, _now

logger = logging.getLogger(__name__)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    title TEXT DEFAULT '',
    active_skill TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT,
    tool_calls_json TEXT,
    tool_call_id TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions(id)
);

CREATE INDEX IF NOT EXISTS idx_messages_session
    ON messages(session_id, id);
"""


class MemoryStore:
    """会话和消息的 SQLite 持久化存储。"""

    def __init__(self, db_path: Path) -> None:
        """初始化存储。

        Args:
            db_path: SQLite 数据库文件路径
        """
        self._db_path = db_path
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn: aiosqlite.Connection | None = None

    async def open(self) -> None:
        """打开数据库并初始化表结构。"""
        self._conn = await aiosqlite.connect(str(self._db_path))
        self._conn.row_factory = aiosqlite.Row
        await self._conn.executescript(SCHEMA_SQL)
        await self._conn.commit()
        logger.info("MemoryStore 已打开: %s", self._db_path)

    async def close(self) -> None:
        """关闭数据库连接。"""
        if self._conn:
            await self._conn.close()
            self._conn = None
            logger.info("MemoryStore 已关闭")

    # ── 会话操作 ────────────────────────────────────────

    async def create_session(self, title: str = "", skill: str | None = None) -> SessionRecord:
        """创建新会话。"""
        session = SessionRecord(title=title, active_skill=skill)
        await self._execute(
            "INSERT INTO sessions (id, title, active_skill, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (session.id, session.title, session.active_skill,
             session.created_at, session.updated_at),
        )
        await self._conn.commit()  # type: ignore[union-attr]
        return session

    async def list_sessions(self) -> list[SessionRecord]:
        """列出所有会话（按更新时间倒序）。"""
        rows = await self._fetch(
            "SELECT * FROM sessions ORDER BY updated_at DESC LIMIT 50"
        )
        return [
            SessionRecord(
                id=r["id"], title=r["title"], active_skill=r["active_skill"],
                created_at=r["created_at"], updated_at=r["updated_at"],
            )
            for r in rows
        ]

    async def update_session(self, session_id: str, title: str | None = None) -> None:
        """更新会话的标题和更新时间。"""
        now = _now()
        if title is not None:
            await self._execute(
                "UPDATE sessions SET title = ?, updated_at = ? WHERE id = ?",
                (title, now, session_id),
            )
        else:
            await self._execute(
                "UPDATE sessions SET updated_at = ? WHERE id = ?",
                (now, session_id),
            )
        await self._conn.commit()  # type: ignore[union-attr]

    async def delete_session(self, session_id: str) -> None:
        """删除会话及其所有消息。"""
        await self.delete_messages(session_id)
        await self._execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        await self._conn.commit()  # type: ignore[union-attr]

    async def delete_messages(self, session_id: str) -> None:
        """删除指定会话的所有消息。"""
        await self._execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        await self._conn.commit()  # type: ignore[union-attr]

    async def get_session(self, session_id: str) -> SessionRecord | None:
        """获取单个会话。"""
        rows = await self._fetch(
            "SELECT * FROM sessions WHERE id = ?", (session_id,)
        )
        if not rows:
            return None
        r = rows[0]
        return SessionRecord(
            id=r["id"], title=r["title"], active_skill=r["active_skill"],
            created_at=r["created_at"], updated_at=r["updated_at"],
        )

    # ── 消息操作 ────────────────────────────────────────

    async def save_message(self, record: MessageRecord) -> None:
        """保存一条消息。"""
        await self._execute(
            "INSERT INTO messages (session_id, role, content, tool_calls_json, "
            "tool_call_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (record.session_id, record.role, record.content,
             record.tool_calls_json, record.tool_call_id, record.created_at),
        )
        await self._conn.commit()  # type: ignore[union-attr]

    async def load_messages(self, session_id: str) -> list[MessageRecord]:
        """加载一个会话的所有消息（按时间排序）。"""
        rows = await self._fetch(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        )
        return [
            MessageRecord(
                session_id=r["session_id"], role=r["role"],
                content=r["content"], tool_calls_json=r["tool_calls_json"],
                tool_call_id=r["tool_call_id"], created_at=r["created_at"],
            )
            for r in rows
        ]

    # ── 内部 ────────────────────────────────────────────

    async def _execute(self, sql: str, params: tuple = ()) -> aiosqlite.Cursor:  # type: ignore[type-arg]
        assert self._conn is not None
        return await self._conn.execute(sql, params)

    async def _fetch(self, sql: str, params: tuple = ()) -> list[aiosqlite.Row]:  # type: ignore[type-arg]
        assert self._conn is not None
        cursor = await self._conn.execute(sql, params)
        rows = await cursor.fetchall()
        return list(rows)
