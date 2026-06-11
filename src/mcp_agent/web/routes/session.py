"""会话管理 API 路由。"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter

from mcp_agent.web.state import get_runtime

logger = logging.getLogger(__name__)

router = APIRouter(tags=["sessions"])


@router.get("/sessions")
async def list_sessions() -> dict[str, Any]:
    """列出历史会话。"""
    runtime = get_runtime()
    if runtime.memory is None:
        return {"sessions": []}
    sessions = await runtime.memory.list_sessions()
    return {
        "sessions": [
            {
                "id": s.id,
                "title": s.title,
                "updated_at": s.updated_at,
                "skill": s.active_skill,
            }
            for s in sessions
        ]
    }


@router.get("/sessions/{session_id}/messages")
async def get_session_messages(session_id: str) -> dict[str, Any]:
    """加载指定会话的消息。"""
    runtime = get_runtime()
    if runtime.memory is None:
        return {"messages": []}
    records = await runtime.memory.load_messages(session_id)
    return {
        "messages": [
            {
                "role": r.role,
                "content": r.content,
                "tool_calls_json": r.tool_calls_json,
            }
            for r in records
        ]
    }


@router.post("/sessions")
async def create_session() -> dict[str, Any]:
    """创建新会话（返回 session_id）。"""
    runtime = get_runtime()
    runtime.new_session()
    sid = await runtime.save_current_session("新对话")
    return {"session_id": sid}


@router.patch("/sessions/{session_id}")
async def rename_session(session_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """重命名指定会话。"""
    runtime = get_runtime()
    if runtime.memory is None:
        return {"ok": False, "error": "记忆存储不可用"}
    title = body.get("title", "").strip()
    if not title:
        return {"ok": False, "error": "标题不能为空"}
    await runtime.memory.update_session(session_id, title=title)
    return {"ok": True, "title": title}


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str) -> dict[str, Any]:
    """删除指定会话。"""
    runtime = get_runtime()
    if runtime.memory is None:
        return {"ok": False, "error": "记忆存储不可用"}
    await runtime.memory.delete_session(session_id)
    return {"ok": True}


@router.get("/tools")
async def list_tools() -> dict[str, Any]:
    """列出当前可用的工具及其描述。"""
    runtime = get_runtime()
    definitions = runtime.registry.get_all_definitions()
    tools_data: list[dict[str, str]] = []
    for d in definitions:
        # 根据命名前缀推断工具来源
        if d.name.startswith("amap_"):
            source = "amap"
        elif d.name.startswith("local_"):
            source = "local"
        else:
            source = "mcp"
        tools_data.append({
            "name": d.name,
            "description": d.description or "",
            "source": source,
        })
    return {"tools": tools_data, "count": len(tools_data)}
