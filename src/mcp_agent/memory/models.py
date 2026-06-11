"""记忆系统数据模型 — 会话和消息的持久化结构。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from pydantic import BaseModel, Field

# 北京时间时区 (UTC+8)
_BEIJING_TZ = timezone(timedelta(hours=8))


def _now() -> str:
    """北京时间 ISO 8601 时间戳。"""
    return datetime.now(_BEIJING_TZ).isoformat()


class SessionRecord(BaseModel):
    """会话记录。"""

    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    title: str = ""
    active_skill: str | None = None
    created_at: str = Field(default_factory=_now)
    updated_at: str = Field(default_factory=_now)


class MessageRecord(BaseModel):
    """消息记录。"""

    session_id: str
    role: str  # user / assistant / system / tool
    content: str | None = None
    tool_calls_json: str | None = None  # JSON 序列化的 ToolCall 列表
    tool_call_id: str | None = None
    created_at: str = Field(default_factory=_now)
