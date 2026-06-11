"""工具系统的 Pydantic 数据模型。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field

from mcp_agent.llm.models import ToolDefinition, ToolParameterSchema


class LocalTool(BaseModel):
    """本地工具封装 — 将 Python 函数包装为模型可调用的工具。"""

    model_config = {"arbitrary_types_allowed": True}

    name: str = ""
    description: str = ""
    parameters: ToolParameterSchema = Field(default_factory=ToolParameterSchema)
    func: Callable[..., Any] | None = None

    def to_definition(self) -> ToolDefinition:
        """生成供 LLM 使用的工具定义。"""
        return ToolDefinition(
            name=self.name,
            description=self.description,
            parameters=self.parameters,
        )


class ToolResult(BaseModel):
    """工具执行结果。"""

    success: bool = True
    content: str = ""
    error: str | None = None

    @classmethod
    def ok(cls, content: str) -> ToolResult:
        """构造成功结果。"""
        return cls(success=True, content=content)

    @classmethod
    def fail(cls, error: str) -> ToolResult:
        """构造失败结果。"""
        return cls(success=False, content="", error=error)
