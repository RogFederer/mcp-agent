"""LLM 适配器抽象基类 — 统一不同模型提供商的调用接口。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator

from .models import LLMResponse, Message, StreamChunk, ToolDefinition


class LLMAdapter(ABC):
    """LLM 适配器抽象基类。

    所有模型提供商（DeepSeek、OpenAI、Claude 等）都通过这个接口接入。
    业务代码只依赖这个接口，不直接依赖具体 SDK。
    """

    @abstractmethod
    async def chat(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
        tool_choice: str | None = None,
    ) -> LLMResponse:
        """发送对话请求，返回完整模型响应。"""
        ...

    async def chat_stream(
        self,
        messages: list[Message],
        tools: list[ToolDefinition] | None = None,
    ) -> AsyncGenerator[StreamChunk, None]:
        """流式对话请求，逐块返回文本或工具调用。默认回退到 chat()。"""
        response = await self.chat(messages, tools)
        if response.content:
            yield StreamChunk(type="text", text=response.content)
        for tc in response.tool_calls:
            yield StreamChunk(type="tool_call", tool_call=tc)

    @abstractmethod
    async def close(self) -> None:
        """关闭底层连接，释放资源。"""
        ...
