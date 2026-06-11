"""DeepSeek API 适配器 — 通过 OpenAI 兼容接口调用 DeepSeek 模型。"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator
from typing import Any, cast

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageFunctionToolCall

from mcp_agent.config.settings import get_settings

from .adapter import LLMAdapter
from .models import (
    FunctionCall,
    LLMResponse,
    Message,
    StreamChunk,
    ToolCall,
    ToolDefinition,
)

logger = logging.getLogger(__name__)


class DeepSeekAdapter(LLMAdapter):
    """DeepSeek API 适配器，使用 OpenAI 兼容格式。"""

    def __init__(self) -> None:
        """从全局配置初始化 DeepSeek 客户端。"""
        settings = get_settings()
        llm_config = settings.get_llm_config()

        if not llm_config.api_key:
            raise ValueError(
                "DEEPSEEK_API_KEY 未设置，请在 .env 文件中配置或设置环境变量"
            )

        self._model = llm_config.model
        self._client = AsyncOpenAI(
            api_key=llm_config.api_key,
            base_url=llm_config.base_url,
        )
        logger.info("DeepSeekAdapter 初始化完成，model=%s, base_url=%s",
                     self._model, llm_config.base_url)

    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
        tool_choice: str | None = None,
    ) -> LLMResponse:
        """调用 DeepSeek Chat API。

        将内部消息和工具定义转为 OpenAI 格式发送，解析返回的文本和工具调用。
        """
        # 构造 OpenAI 格式的消息列表
        openai_messages = [msg.to_openai() for msg in messages]

        # 构造 OpenAI 格式的工具列表
        openai_tools = None
        if tools:
            openai_tools = [t.to_openai() for t in tools]

        # tool_choice 参数映射
        tc_value: Any = "auto"
        if tool_choice == "none":
            tc_value = "none"
        elif tool_choice == "required":
            tc_value = "required"

        logger.debug("调用 DeepSeek API，消息数=%d，工具数=%d",
                      len(openai_messages), len(openai_tools or []))

        # 调用 API
        response = await self._client.chat.completions.create(
            model=self._model,
            messages=openai_messages,  # type: ignore[arg-type]
            tools=openai_tools,  # type: ignore[arg-type]
            tool_choice=tc_value,
        )

        choice = response.choices[0]
        finish_reason = choice.finish_reason or "stop"

        # 解析工具调用
        tool_calls: list[ToolCall] = []
        if choice.message.tool_calls:
            for tc in choice.message.tool_calls:
                # 只处理标准 function 类型的 tool call
                if not hasattr(tc, "function"):
                    continue
                ftc = cast(ChatCompletionMessageFunctionToolCall, tc)
                # DeepSeek 返回的 arguments 可能是 JSON 字符串
                args: Any = ftc.function.arguments
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except json.JSONDecodeError:
                        logger.warning("工具参数 JSON 解析失败: %s", args)
                        args = {}
                tool_calls.append(
                    ToolCall(
                        id=ftc.id,
                        function=FunctionCall(name=ftc.function.name, arguments=args),
                    )
                )

        logger.debug("DeepSeek 响应: finish_reason=%s, content_len=%d, tool_calls=%d",
                      finish_reason,
                      len(choice.message.content or ""),
                      len(tool_calls))

        return LLMResponse(
            content=choice.message.content,
            tool_calls=tool_calls,
            finish_reason=finish_reason,
        )

    async def chat_stream(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
    ) -> AsyncGenerator[StreamChunk, None]:
        """流式调用 DeepSeek API，逐块产出文本或工具调用。

        - 文本增量：实时产出 StreamChunk(type="text", text="...")
        - 工具调用：在流结束后统一产出完整的 StreamChunk(type="tool_call", ...)
        """
        openai_messages = [msg.to_openai() for msg in messages]
        openai_tools = None
        if tools:
            openai_tools = [t.to_openai() for t in tools]

        stream = await self._client.chat.completions.create(
            model=self._model,
            messages=openai_messages,  # type: ignore[arg-type]
            tools=openai_tools,  # type: ignore[arg-type]
            stream=True,
        )
        stream = cast(Any, stream)  # openai SDK union type 窄化

        # 工具调用流式缓冲区
        tc_buffers: dict[int, dict[str, Any]] = {}

        async for chunk in stream:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta is None:
                continue

            # 文本增量 → 实时产出
            if delta.content:
                yield StreamChunk(type="text", text=delta.content)

            # 工具调用增量 → 累积
            if delta.tool_calls:
                for tc_delta in delta.tool_calls:
                    idx = tc_delta.index
                    if idx not in tc_buffers:
                        tc_buffers[idx] = {"id": "", "name": "", "args": ""}
                    buf = tc_buffers[idx]
                    if tc_delta.id:
                        buf["id"] = tc_delta.id
                    if tc_delta.function:
                        if tc_delta.function.name:
                            buf["name"] = tc_delta.function.name
                        if tc_delta.function.arguments:
                            buf["args"] += tc_delta.function.arguments

            # 流结束，产出累积的工具调用
            finish = chunk.choices[0].finish_reason
            if finish == "tool_calls" and tc_buffers:
                for idx in sorted(tc_buffers):
                    buf = tc_buffers[idx]
                    args: Any = {}
                    if buf["args"]:
                        try:
                            args = json.loads(buf["args"])
                        except json.JSONDecodeError:
                            logger.warning("流式工具参数 JSON 解析失败")
                    yield StreamChunk(
                        type="tool_call",
                        tool_call=ToolCall(
                            id=buf["id"],
                            function=FunctionCall(name=buf["name"], arguments=args),
                        ),
                    )

    async def close(self) -> None:
        """关闭 HTTP 客户端。"""
        await self._client.close()
        logger.info("DeepSeekAdapter 已关闭")
