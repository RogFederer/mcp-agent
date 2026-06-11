"""FastAPI Web 服务 — Agent 聊天 Web UI 的后端。

启动时初始化 AgentRuntime，管理其生命周期。
通过路由模块暴露 SSE 流式聊天和会话管理 API。
"""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from mcp_agent.agent.runtime import AgentRuntime
from mcp_agent.config.settings import get_settings
from mcp_agent.web.state import clear_runtime, get_runtime, set_runtime

from .routes import chat, session

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """FastAPI 生命周期：启动时初始化 Agent，关闭时释放资源。"""
    settings = get_settings()
    config = settings.get_app_config()

    logger.info("正在启动 AgentRuntime...")
    runtime = AgentRuntime(config)
    await runtime.initialize()
    set_runtime(runtime)

    tool_count = runtime.registry.tool_count
    logger.info("Web 服务已启动，工具=%d，访问 http://localhost:8000", tool_count)

    yield  # 服务运行中

    logger.info("正在关闭 AgentRuntime...")
    await runtime.shutdown()
    clear_runtime()


# ── FastAPI 应用 ──────────────────────────────────────────

static_dir = Path(__file__).parent / "static"
templates_dir = Path(__file__).parent / "templates"

app = FastAPI(
    title="mcp-agent",
    description="城市出行 AI Agent — Web 聊天界面",
    version="0.1.0",
    lifespan=lifespan,
)

# 静态文件（JS/CSS）
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# 注册路由
app.include_router(chat.router, prefix="/api")
app.include_router(session.router, prefix="/api")


# ── 主页面 ────────────────────────────────────────────────


@app.get("/")
async def index() -> HTMLResponse:
    """返回聊天主页面。"""
    html_path = templates_dir / "chat.html"
    if not html_path.exists():
        return HTMLResponse("<h1>chat.html 模板未找到</h1>", status_code=500)
    content = html_path.read_text(encoding="utf-8")
    return HTMLResponse(content)


@app.get("/api/health")
async def health() -> dict[str, Any]:
    """健康检查端点。"""
    runtime = get_runtime()
    return {
        "status": "ok",
        "tools": runtime.registry.tool_count,
        "mcp_connected": runtime.mcp_manager is not None,
    }
