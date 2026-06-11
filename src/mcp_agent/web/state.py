"""Web 模块共享状态 — AgentRuntime 引用和会话缓存。

从 server.py 拆分出来，避免 server ↔ routes 循环导入。
"""

from __future__ import annotations

from mcp_agent.agent.runtime import AgentRuntime
from mcp_agent.agent.session import SessionState

# 模块级 AgentRuntime 引用，通过 lifespan 管理
_runtime: AgentRuntime | None = None

# 内存中的会话缓存：session_id → SessionState
_sessions: dict[str, SessionState] = {}


def set_runtime(runtime: AgentRuntime) -> None:
    """设置当前运行时实例。"""
    global _runtime
    _runtime = runtime


def get_runtime() -> AgentRuntime:
    """获取当前运行时实例。"""
    if _runtime is None:
        raise RuntimeError("AgentRuntime 尚未初始化")
    return _runtime


def clear_runtime() -> None:
    """清除运行时实例。"""
    global _runtime
    _runtime = None
    _sessions.clear()
