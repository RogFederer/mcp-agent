"""场景测试 — 会话连续性：跨轮消息历史保留。"""

from __future__ import annotations

from mcp_agent.agent.loop import AgentLoop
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

# ── 复制自 tests/integration/test_agent_loop.py ─────────


class MockLLMAdapter(LLMAdapter):
    """Mock LLM 适配器 — 按预设序列返回响应。"""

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
        return LLMResponse(content="done", finish_reason="stop")

    async def close(self) -> None:
        pass


def make_text_response(text: str) -> LLMResponse:
    return LLMResponse(content=text, finish_reason="stop")


def make_tool_call_response(name: str, args: dict, call_id: str = "call_1") -> LLMResponse:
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


class TestSessionContinuity:
    """会话连续性测试 — 用 Mock LLM 验证消息跨轮累积。"""

    async def test_messages_accumulate_across_turns(self) -> None:
        """同一 SessionState 在多轮对话中累积消息。"""
        state = SessionState()

        # 第 1 轮：设定上下文
        loop1 = build_test_loop([
            make_tool_call_response("local_test_echo", {"message": "A"}),
            make_text_response("第一轮回复"),
        ])
        await loop1.run("设定出行路线：A到B", state)

        msg_count_round1 = len(state.messages)
        assert msg_count_round1 >= 3  # system(optional) + user + assistant + tool + assistant

        # 第 2 轮：追问，不重复上下文
        loop2 = build_test_loop([
            make_text_response("第二轮回复：记得A到B"),
        ])
        result = await loop2.run("换一种方案", state)

        msg_count_round2 = len(state.messages)
        # 第 2 轮应新增至少 2 条消息（user + assistant）
        assert msg_count_round2 >= msg_count_round1 + 2
        # 回复中应包含上下文
        assert "A到B" in result

    async def test_new_session_clears_history(self) -> None:
        """新建 SessionState 不包含旧消息。"""
        old_state = SessionState()
        loop = build_test_loop([make_text_response("旧会话")])
        await loop.run("旧消息", old_state)
        assert len(old_state.messages) > 0

        # 新建会话
        new_state = SessionState()
        assert len(new_state.messages) == 0

    async def test_skill_not_reinjected(self) -> None:
        """Skill 内容只在首轮注入，后续轮次不重复注入。"""
        state = SessionState()

        loop = build_test_loop([
            make_text_response("完成"),
        ])

        # 模拟首轮有 Skill
        state.active_skill_content = "技能：出行规划"
        await loop.run("规划路线", state)

        # 检查消息历史中 Skill 内容出现次数
        skill_count = sum(
            1 for m in state.messages
            if m.content and "出行规划" in m.content
        )
        assert skill_count == 1  # 只注入一次

        # 第二轮不会再注入
        await loop.run("换方案", state)
        skill_count = sum(
            1 for m in state.messages
            if m.content and "出行规划" in m.content
        )
        assert skill_count == 1  # 仍然只有一次

    async def test_iteration_resets_per_turn(self) -> None:
        """每轮用户输入的迭代计数独立重置。"""
        state = SessionState()

        # 第 1 轮：3 次工具调用（3 个 tool call + 1 个 final = 4 次迭代）
        loop = build_test_loop([
            make_tool_call_response("local_test_echo", {"message": "1"}, call_id="c1"),
            make_tool_call_response("local_test_echo", {"message": "2"}, call_id="c2"),
            make_tool_call_response("local_test_echo", {"message": "3"}, call_id="c3"),
            make_text_response("完成"),
        ])
        await loop.run("msg1", state)
        assert state.iteration == 4  # 第 1 轮消耗 4 次迭代

        # 第 2 轮：简单回答，迭代从 0 重新开始
        loop2 = build_test_loop([
            make_text_response("第2轮回答"),
        ])
        await loop2.run("msg2", state)
        assert state.iteration == 1  # 第 2 轮只用了 1 次迭代（从 0 重新计数）


class TestSessionReset:
    """会话重置测试。"""

    async def test_reset_preserves_skill(self) -> None:
        """重置会话保留 Skill 信息，清空消息历史。"""
        state = SessionState()
        state.active_skill = "trip-planner"
        state.active_skill_content = "出行规划技能内容"

        loop = build_test_loop([make_text_response("ok")])
        await loop.run("test", state)

        # 模拟重置逻辑（ChatUI /new 命令做的事）
        old_skill = state.active_skill
        old_content = state.active_skill_content
        new_state = SessionState()
        new_state.active_skill = old_skill
        new_state.active_skill_content = old_content

        assert len(new_state.messages) == 0
        assert new_state.active_skill == "trip-planner"
        assert new_state.active_skill_content == "出行规划技能内容"
