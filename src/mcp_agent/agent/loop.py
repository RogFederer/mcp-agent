"""Agent 主循环 — 用户输入 → LLM → 工具调用 → 执行 → 循环 → 最终回答。"""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator

from mcp_agent.llm.adapter import LLMAdapter
from mcp_agent.llm.models import Message, ToolCall, ToolDefinition
from mcp_agent.policy.approval import ApprovalPolicy
from mcp_agent.policy.models import ApprovalResult
from mcp_agent.tools.executor import LocalToolExecutor
from mcp_agent.tools.models import ToolResult
from mcp_agent.tools.registry import ToolRouter

from .session import SessionState

logger = logging.getLogger(__name__)


class LoopLimitReachedError(Exception):
    """Agent Loop 达到最大循环次数。"""


class DuplicateToolCallError(Exception):
    """检测到重复工具调用。"""


class AgentLoop:
    """Agent 主循环控制器。

    负责：
    - 用户输入 → LLM 调用 → 工具执行 → 结果回传 → 循环
    - 循环安全：最大次数、重复检测、超时保护
    - 异常情况下的优雅终止

    使用方式：
        loop = AgentLoop(llm_adapter, tool_router, executor)
        result = await loop.run("用户输入", state)
    """

    def __init__(
        self,
        llm_adapter: LLMAdapter,
        tool_router: ToolRouter,
        executor: LocalToolExecutor,
        *,
        max_iterations: int = 30,
        max_duplicate_calls: int = 3,
        system_prompt: str | None = None,
    ) -> None:
        """初始化 Agent 主循环。

        Args:
            llm_adapter: LLM 适配器
            tool_router: 工具路由器
            executor: 本地工具执行器
            max_iterations: 最大循环次数（一次 LLM 调用算一次迭代）
            max_duplicate_calls: 相同工具+参数的最大允许重复次数
            system_prompt: 默认系统提示词（Skill 加载时会覆盖）
        """
        self._llm = llm_adapter
        self._tool_router = tool_router
        self._executor = executor
        self._max_iterations = max_iterations
        self._max_duplicate_calls = max_duplicate_calls
        self._system_prompt = system_prompt
        self._policy = ApprovalPolicy()

    async def run(self, user_input: str, state: SessionState | None = None) -> str:
        """执行 Agent 主循环。

        Args:
            user_input: 用户输入文本
            state: 会话状态，如果为 None 则创建新状态

        Returns:
            Agent 的最终文本回复

        Raises:
            LoopLimitReachedError: 达到最大循环次数仍未结束
            DuplicateToolCallError: 检测到过多重复工具调用
        """
        if state is None:
            state = SessionState()

        # 每轮用户输入独立计数迭代次数和重复检测
        state.iteration = 0
        state._recent_tool_calls.clear()

        # 初始化消息历史
        if not state.messages:
            # 首次对话：加入 system prompt
            if self._system_prompt:
                state.add_message(Message.system(self._system_prompt))
            # 如有 Skill 内容，也注入
            if state.active_skill_content:
                state.add_message(Message.system(state.active_skill_content))
        state.add_message(Message.user(user_input))

        logger.info("Agent Loop 开始，max_iterations=%d", self._max_iterations)

        while state.iteration < self._max_iterations:
            state.iteration += 1
            logger.debug("迭代 %d/%d", state.iteration, self._max_iterations)

            # 1. 构建工具列表（不含 Skill 时也可能没有工具）
            all_defs = self._tool_router.registry.get_all_definitions()
            tools: list[ToolDefinition] | None = all_defs if all_defs else None

            # 2. 调用 LLM
            try:
                response = await self._llm.chat(
                    messages=state.messages,
                    tools=tools,
                )
            except Exception as e:
                logger.exception("LLM 调用失败")
                return f"抱歉，模型调用出现错误：{e}"

            # 3. 模型没有工具调用 → 最终回答
            if not response.has_tool_calls:
                content = response.content or ""
                state.add_message(Message.assistant(content=content))
                logger.info("Agent Loop 完成，共 %d 次迭代", state.iteration)
                return content

            # 4. 处理工具调用
            # 先记录助手消息（含 tool_calls）
            state.add_message(
                Message.assistant(
                    content=response.content,
                    tool_calls=response.tool_calls,
                )
            )

            # 5. 逐个执行工具调用
            for tc in response.tool_calls:
                tool_result = await self._execute_tool(tc, state)

                # 将工具结果回传给模型
                state.add_message(
                    Message.tool_result(
                        tool_call_id=tc.id,
                        content=tool_result.content if tool_result.success
                        else f"错误: {tool_result.error}",
                    )
                )

        # 达到最大循环次数
        logger.warning("达到最大循环次数 %d，强制终止", self._max_iterations)
        raise LoopLimitReachedError(
            f"Agent 在 {self._max_iterations} 次迭代后仍未结束，请简化您的问题"
        )

    async def run_stream(
        self, user_input: str, state: SessionState | None = None
    ) -> AsyncGenerator[str, None]:
        """流式版本的 run() — 实时产出文本块供 UI 渲染。

        工具调用在后台静默执行，不产出给 UI。
        文本响应逐 token 产出。

        Args:
            user_input: 用户输入文本
            state: 会话状态

        Yields:
            文本增量片段（str），累积即为完整回复
        """
        if state is None:
            state = SessionState()

        # 每轮独立计数
        state.iteration = 0
        state._recent_tool_calls.clear()

        if not state.messages:
            if self._system_prompt:
                state.add_message(Message.system(self._system_prompt))
            if state.active_skill_content:
                state.add_message(Message.system(state.active_skill_content))
        state.add_message(Message.user(user_input))

        while state.iteration < self._max_iterations:
            state.iteration += 1

            all_defs = self._tool_router.registry.get_all_definitions()
            tools: list[ToolDefinition] | None = all_defs if all_defs else None

            # 用流式接口收集文本和工具调用
            text_buffer = ""
            stream_tool_calls: list[ToolCall] = []

            try:
                async for chunk in self._llm.chat_stream(
                    messages=state.messages,
                    tools=tools,
                ):
                    if chunk.type == "text" and chunk.text:
                        text_buffer += chunk.text
                        yield chunk.text
                    elif chunk.type == "tool_call" and chunk.tool_call:
                        stream_tool_calls.append(chunk.tool_call)
            except Exception as e:
                logger.exception("LLM 流式调用失败")
                yield f"\n抱歉，模型调用出现错误：{e}"
                return

            # 无工具调用 → 最终回答（文本已通过 yield 产出）
            if not stream_tool_calls:
                state.add_message(Message.assistant(content=text_buffer))
                return

            # 有工具调用 → 后台执行
            state.add_message(
                Message.assistant(content=text_buffer or None, tool_calls=stream_tool_calls)
            )

            for tc in stream_tool_calls:
                try:
                    result = await self._execute_tool(tc, state)
                except DuplicateToolCallError:
                    yield f"\n⚠ 检测到重复调用 {tc.function.name}，已跳过"
                    continue

                state.add_message(
                    Message.tool_result(
                        tool_call_id=tc.id,
                        content=result.content if result.success
                        else f"错误: {result.error}",
                    )
                )

        yield f"\n⚠ 达到最大迭代次数 {self._max_iterations}，已终止"

    async def _execute_tool(
        self, tool_call: ToolCall, state: SessionState
    ) -> ToolResult:
        """执行单个工具调用，包含安全检查和重复检测。

        Args:
            tool_call: 模型请求的工具调用
            state: 当前会话状态

        Returns:
            ToolResult 执行结果
        """
        tool_name = tool_call.function.name
        params = tool_call.function.arguments

        # 安全策略检查
        approval = self._policy.check(tool_name)
        if approval == ApprovalResult.DENY:
            logger.warning("安全策略拒绝工具调用: %s (PAYMENT)", tool_name)
            return ToolResult.fail(f"工具 '{tool_name}' 已被安全策略禁止（支付操作不允许自动执行）")
        if approval == ApprovalResult.ASK_USER:
            logger.info("工具调用需用户确认: %s", tool_name)

        # 重复检测
        dup_count = state.count_recent_duplicates(tool_name, params)
        if dup_count >= self._max_duplicate_calls:
            logger.warning(
                "检测到重复工具调用: %s (第 %d 次)，已拒绝",
                tool_name, dup_count + 1,
            )
            raise DuplicateToolCallError(
                f"工具 '{tool_name}' 以相同参数被调用了 {dup_count + 1} 次，"
                f"已超过最大允许次数 {self._max_duplicate_calls}"
            )

        state.add_tool_call_record(tool_name, params)

        # 查找执行器
        executor_func = self._tool_router.get_executor(tool_name)
        if executor_func is None:
            logger.warning("未找到工具执行器: %s", tool_name)
            return ToolResult.fail(f"未找到工具 '{tool_name}'")

        # 执行
        return await self._executor.execute(tool_name, params, executor_func)
