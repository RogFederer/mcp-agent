"""工具注册中心 — 管理本地工具和 MCP 工具的注册、查询和路由。"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from mcp_agent.llm.models import ToolDefinition

from .models import LocalTool

logger = logging.getLogger(__name__)


class ToolRegistry:
    """工具注册中心，管理所有可用工具的定义和执行函数。

    支持两种工具来源：
    - 本地工具（local.* 命名空间）：直接注册 Python 函数
    - MCP 工具（amap.* 等命名空间）：由 MCPToolAdapter 动态注册
    """

    def __init__(self) -> None:
        # name → LocalTool 映射
        self._tools: dict[str, LocalTool] = {}
        # name → 执行函数（MCP 工具用，非 LocalTool 包装）
        self._executors: dict[str, Callable[..., Any]] = {}

    def register_local(self, tool: LocalTool) -> None:
        """注册本地工具。名称自动添加 local_ 前缀（如果没有的话）。

        注意：DeepSeek API 要求工具名只能包含 [a-zA-Z0-9_-]，不能含点号。
        """
        name = tool.name
        if not name.startswith("local_"):
            name = f"local_{name}"
            tool.name = name
        self._tools[name] = tool
        if tool.func is not None:
            self._executors[name] = tool.func
        logger.debug("注册本地工具: %s", name)

    def register_mcp_tools(self, tools: list[ToolDefinition], executor: Callable[..., Any]) -> None:
        """批量注册 MCP Server 的工具定义和执行代理。

        注意：所有工具共享同一个 executor 函数。
        如果每个工具需要不同的 executor，请使用 register_tool_definition()。
        """
        for tool_def in tools:
            self.register_tool_definition(tool_def, executor)
        logger.debug("批量注册 MCP 工具: %d 个", len(tools))

    def register_tool_definition(
        self, tool_def: ToolDefinition, executor: Callable[..., Any]
    ) -> None:
        """注册单个工具定义和执行函数。

        适用于需要为每个工具指定不同 executor 的场景（如 MCP 工具）。
        与 register_local 的区别：不要求 func 属性，直接接受 ToolDefinition。

        Args:
            tool_def: 工具定义（含名称、描述、参数 Schema）
            executor: 异步执行函数
        """
        self._tools[tool_def.name] = LocalTool(
            name=tool_def.name,
            description=tool_def.description,
            parameters=tool_def.parameters,
        )
        self._executors[tool_def.name] = executor
        logger.debug("注册工具定义: %s", tool_def.name)

    def get_definition(self, name: str) -> ToolDefinition | None:
        """获取单个工具的定义。"""
        tool = self._tools.get(name)
        return tool.to_definition() if tool else None

    def get_all_definitions(self) -> list[ToolDefinition]:
        """获取所有已注册工具的定义（供 LLM 上下文使用）。"""
        return [tool.to_definition() for tool in self._tools.values()]

    def get_executor(self, name: str) -> Callable[..., Any] | None:
        """获取工具的执行函数。"""
        return self._executors.get(name)

    def has_tool(self, name: str) -> bool:
        """检查工具是否已注册。"""
        return name in self._executors

    @property
    def tool_count(self) -> int:
        """已注册工具总数。"""
        return len(self._tools)

    def list_tools(self) -> list[str]:
        """列出所有已注册工具的名称。"""
        return sorted(self._tools.keys())


class ToolRouter:
    """工具路由器 — 根据工具名称将调用分发到正确的执行器。

    当前阶段仅支持本地工具。Phase 3 接入 MCP 后，会自动路由 amap.* 到 MCPToolAdapter。
    """

    def __init__(self, registry: ToolRegistry) -> None:
        self._registry = registry

    def get_executor(self, tool_name: str) -> Callable[..., Any] | None:
        """根据工具名称获取执行函数。"""
        executor = self._registry.get_executor(tool_name)
        if executor is not None:
            return executor
        # 阶段占位：后续可在此处扩展 MCP 命名空间匹配
        logger.warning("未找到工具执行器: %s", tool_name)
        return None

    @property
    def registry(self) -> ToolRegistry:
        """获取底层注册中心。"""
        return self._registry
