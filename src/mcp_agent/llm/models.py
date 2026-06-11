"""LLM 交互的 Pydantic 数据模型 — 与 OpenAI/DeepSeek API 格式对齐。"""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, Field

# ── 消息模型 ──────────────────────────────────────────────


class FunctionCall(BaseModel):
    """模型请求调用的工具函数。"""

    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolCall(BaseModel):
    """模型返回的工具调用（OpenAI 格式）。"""

    id: str
    type: Literal["function"] = "function"
    function: FunctionCall


class ToolResultMessage(BaseModel):
    """工具执行结果，回传给模型。"""

    role: Literal["tool"] = "tool"
    tool_call_id: str
    content: str


class Message(BaseModel):
    """通用消息 — 支持 user / assistant / system / tool 四种角色。"""

    role: Literal["system", "user", "assistant", "tool"]
    content: str | None = None
    tool_calls: list[ToolCall] | None = None
    tool_call_id: str | None = None
    name: str | None = None

    @classmethod
    def user(cls, content: str) -> Message:
        """快捷构造用户消息。"""
        return cls(role="user", content=content)

    @classmethod
    def assistant(
        cls,
        content: str | None = None,
        tool_calls: list[ToolCall] | None = None,
    ) -> Message:
        """快捷构造助手消息。"""
        return cls(role="assistant", content=content, tool_calls=tool_calls)

    @classmethod
    def system(cls, content: str) -> Message:
        """快捷构造系统消息。"""
        return cls(role="system", content=content)

    @classmethod
    def tool_result(cls, tool_call_id: str, content: str) -> Message:
        """快捷构造工具结果消息。"""
        return cls(role="tool", tool_call_id=tool_call_id, content=content)

    def to_openai(self) -> dict[str, Any]:
        """转为 OpenAI API 兼容的消息字典。"""
        result: dict[str, Any] = {"role": self.role}

        if self.content is not None:
            result["content"] = self.content

        if self.tool_calls is not None:
            result["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": tc.type,
                    "function": {
                        "name": tc.function.name,
                        "arguments": json.dumps(tc.function.arguments, ensure_ascii=False),
                    },
                }
                for tc in self.tool_calls
            ]

        if self.tool_call_id is not None:
            result["tool_call_id"] = self.tool_call_id

        if self.name is not None:
            result["name"] = self.name

        return result


# ── 工具定义模型 ──────────────────────────────────────────


class ToolParameterProperty(BaseModel):
    """JSON Schema 参数属性。"""

    type: str = "string"
    description: str = ""


class ToolParameterSchema(BaseModel):
    """工具参数 JSON Schema。"""

    type: Literal["object"] = "object"
    properties: dict[str, ToolParameterProperty] = Field(default_factory=dict)
    required: list[str] = Field(default_factory=list)


class ToolDefinition(BaseModel):
    """工具定义 — 描述一个可供模型调用的工具。"""

    name: str
    description: str
    parameters: ToolParameterSchema = Field(default_factory=ToolParameterSchema)

    def to_openai(self) -> dict[str, Any]:
        """转为 OpenAI function calling 格式。"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        name: {"type": prop.type, "description": prop.description}
                        for name, prop in self.parameters.properties.items()
                    },
                    "required": self.parameters.required,
                },
            },
        }


# ── LLM 响应模型 ─────────────────────────────────────────


class LLMResponse(BaseModel):
    """LLM 调用的统一返回格式。"""

    content: str | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    finish_reason: str | None = None  # "stop" | "tool_calls" | "length"

    @property
    def has_tool_calls(self) -> bool:
        """是否包含工具调用。"""
        return len(self.tool_calls) > 0

    @property
    def is_final(self) -> bool:
        """是否是最终回答（无工具调用，模型主动停止）。"""
        return not self.has_tool_calls and self.finish_reason == "stop"


# ── 流式响应模型 ─────────────────────────────────────────


class StreamChunk(BaseModel):
    """流式响应的单个块。

    type="text" 时 text 字段有值，表示一个文本增量片段。
    type="tool_call" 时 tool_call 字段有值，表示一个完成的工具调用。
    """

    type: Literal["text", "tool_call"]
    text: str | None = None
    tool_call: ToolCall | None = None
