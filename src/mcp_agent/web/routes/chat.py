"""聊天 API 路由 — SSE 流式对话。"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from mcp_agent.web.state import _sessions, get_runtime

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])


class ChatRequest(BaseModel):
    """聊天请求。"""

    message: str
    session_id: str | None = None


@router.post("/chat/stream")
async def chat_stream(req: ChatRequest, http_req: Request) -> StreamingResponse:
    """SSE 流式聊天端点。

    客户端发送 POST 请求，服务端返回 text/event-stream，
    每拿到一个 token 就推送给客户端。

    事件格式：
      data: {"token": "文本片段"}

      data: {"done": true, "session_id": "xxx"}

      data: {"error": "错误信息"}
    """
    runtime = get_runtime()

    # 获取或创建会话
    session = _sessions.get(req.session_id) if req.session_id else None
    if session is None:
        session = runtime.new_session()

    # 同步 runtime 的当前会话状态（解决 _session_id 单例残留问题）
    runtime._session = session
    runtime._session_id = req.session_id  # 新会话为 None，已有会话为实际 ID

    # 确保已有 DB 会话记录（用于侧边栏即时刷新）
    db_sid = req.session_id
    if db_sid is None:
        # 先创建 DB 记录，再流式对话
        db_sid = await runtime.save_current_session("新对话")

    async def generate() -> AsyncGenerator[str, None]:
        """SSE 事件生成器。"""
        nonlocal db_sid
        try:
            # 立即通知前端会话已创建，侧边栏可即时显示（不等完整回复）
            if db_sid:
                _sessions[db_sid] = session
            start_data = json.dumps(
                {"start": True, "session_id": db_sid}, ensure_ascii=False
            )
            yield f"data: {start_data}\n\n"

            async for chunk in runtime.chat_stream(req.message, session):
                if await http_req.is_disconnected():
                    break
                data = json.dumps({"token": chunk}, ensure_ascii=False)
                yield f"data: {data}\n\n"

            # 持久化（标题会自动生成）
            runtime._session = session
            db_sid = await runtime.save_current_session() or db_sid
            if db_sid:
                _sessions[db_sid] = session

            # 流结束
            done_data = json.dumps({"done": True, "session_id": db_sid})
            yield f"data: {done_data}\n\n"

        except Exception as e:
            logger.exception("SSE 流式聊天异常")
            err = json.dumps({"error": str(e)}, ensure_ascii=False)
            yield f"data: {err}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
