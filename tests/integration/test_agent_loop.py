"""测试 Agent Loop — 使用 Mock LLM 验证循环控制逻辑。"""

from __future__ import annotations

import pytest

from mcp_agent.agent.loop import AgentLoop, DuplicateToolCallError, LoopLimitReachedError
from mcp_agent.agent.session import SessionState
from mcp_agent.llm.adapter import LLMAdapter
from mcp_agent.llm.models import (
    FunctionCall,
    LLMResponse,
    Message,
    ToolCall,
    ToolDefinition,
    ToolParameterProperty,
    ToolParameterSchema,
)
from mcp_agent.tools.executor import LocalToolExecutor
from mcp_agent.tools.models import LocalTool
from mcp_agent.tools.registry import ToolRegistry, ToolRouter

# ── Mock LLM 适配器 ─────────────────────────────────────


class MockLLMAdapter(LLMAdapter):
    """Mock LLM 适配器 — 按预设序列返回响应。

    通过 responses 列表控制每次调用的返回值，支持：
    - 纯文本回复（无 tool_calls）
    - 带 tool_calls 的回复
    - 多次 tool_calls 后最终文本回复
    """

    def __init__(self, responses: list[LLMResponse]) -> None:
        self.responses = responses
        self.call_count = 0
        self.last_messages: list[Message] = []

    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
        tool_choice: str | None = None,
    ) -> LLMResponse:
        self.call_count += 1
        self.last_messages = messages
        if self.call_count <= len(self.responses):
            return self.responses[self.call_count - 1]
        # 超出预设响应数时返回"停止"
        return LLMResponse(content="done", finish_reason="stop")

    async def close(self) -> None:
        pass


# ── 测试辅助函数 ────────────────────────────────────────


def make_text_response(text: str) -> LLMResponse:
    """构造纯文本响应。"""
    return LLMResponse(content=text, finish_reason="stop")


def make_tool_call_response(name: str, args: dict, call_id: str = "call_1") -> LLMResponse:
    """构造工具调用响应。"""
    return LLMResponse(
        tool_calls=[
            ToolCall(id=call_id, function=FunctionCall(name=name, arguments=args))
        ],
        finish_reason="tool_calls",
    )


def build_test_loop(
    mock_responses: list[LLMResponse],
    max_iterations: int = 10,
    max_duplicate_calls: int = 3,
) -> AgentLoop:
    """构建用于测试的 Agent Loop，包含一个简单工具。"""
    registry = ToolRegistry()
    router = ToolRouter(registry)

    # 注册一个简单测试工具
    def echo(message: str) -> str:
        return f"echo: {message}"

    registry.register_local(
        LocalTool(
            name="test_echo",
            description="回显消息",
            parameters=ToolParameterSchema(
                properties={
                    "message": ToolParameterProperty(
                        type="string", description="要回显的消息"
                    ),
                },
                required=["message"],
            ),
            func=echo,
        )
    )

    mock_llm = MockLLMAdapter(mock_responses)
    executor = LocalToolExecutor(tool_timeout=5.0)
    return AgentLoop(
        llm_adapter=mock_llm,
        tool_router=router,
        executor=executor,
        max_iterations=max_iterations,
        max_duplicate_calls=max_duplicate_calls,
    )


# ── 测试用例 ────────────────────────────────────────────


class TestBasicConversation:
    """基本对话流程测试。"""

    async def test_simple_text_response(self) -> None:
        """纯文本对话，无工具调用。"""
        loop = build_test_loop([
            make_text_response("你好！有什么可以帮你的？"),
        ])
        result = await loop.run("你好")
        assert "你好" in result

    async def test_single_tool_call(self) -> None:
        """一次工具调用后返回文本。"""
        loop = build_test_loop([
            make_tool_call_response("local_test_echo", {"message": "hello"}),
            make_text_response("工具调用完成"),
        ])
        result = await loop.run("echo hello")
        assert "工具调用完成" in result

    async def test_multi_turn_tool_calls(self) -> None:
        """多次工具调用。"""
        loop = build_test_loop([
            make_tool_call_response("local_test_echo", {"message": "A"}, call_id="c1"),
            make_tool_call_response("local_test_echo", {"message": "B"}, call_id="c2"),
            make_text_response("两次工具调用完成"),
        ])
        result = await loop.run("echo A and B")
        assert "两次工具调用完成" in result


class TestLoopSafety:
    """循环安全机制测试。"""

    async def test_max_iterations(self) -> None:
        """达到最大循环次数时抛出异常。"""
        # 始终返回工具调用，永不停止
        responses = [
            make_tool_call_response("local_test_echo", {"message": "x"}, call_id=f"c{i}")
            for i in range(5)
        ]
        loop = build_test_loop(responses, max_iterations=3)

        with pytest.raises(LoopLimitReachedError):
            await loop.run("infinite loop")

    async def test_duplicate_detection(self) -> None:
        """检测重复工具调用。"""
        # 三次相同的工具调用
        responses = [
            make_tool_call_response("local_test_echo", {"message": "same"}),
            make_tool_call_response("local_test_echo", {"message": "same"}),
            make_tool_call_response("local_test_echo", {"message": "same"}),
        ]
        loop = build_test_loop(responses, max_duplicate_calls=2)

        with pytest.raises(DuplicateToolCallError):
            await loop.run("repeat")

    async def test_unknown_tool(self) -> None:
        """调用未注册的工具 — 应优雅处理而非崩溃。"""
        loop = build_test_loop([
            make_tool_call_response("local.nonexistent", {}),
            make_text_response("忽略错误，继续回答"),
        ])
        result = await loop.run("use bad tool")
        assert "继续回答" in result


class TestSessionState:
    """会话状态测试。"""

    async def test_session_messages_accumulate(self) -> None:
        """会话消息正确累积。"""
        state = SessionState()
        state.add_message(Message.system("系统提示"))
        state.add_message(Message.user("用户消息"))

        loop = build_test_loop([
            make_tool_call_response("local_test_echo", {"message": "x"}),
            make_text_response("完成"),
        ])
        await loop.run("test", state)

        # 验证消息历史包含所有关键消息
        roles = [m.role for m in state.messages]
        assert "system" in roles
        assert "user" in roles
        assert "assistant" in roles
        assert "tool" in roles
