"""MCP 工具适配器 — 将 MCP Tool 转换并注册到 ToolRegistry。

负责：
1. MCP Tool → ToolDefinition 格式转换
2. 命名空间前缀处理（maps_geo → amap_maps_geo，用下划线避免 DeepSeek 兼容问题）
3. 创建异步执行器函数，桥接到 MCPManager.call_tool()
"""

from __future__ import annotations

import json
import logging
from typing import Any

from mcp.types import CallToolResult, Tool

from mcp_agent.llm.models import ToolDefinition, ToolParameterProperty, ToolParameterSchema
from mcp_agent.tools.registry import ToolRegistry

from .manager import MCPManager

logger = logging.getLogger(__name__)


class MCPToolAdapter:
    """MCP 工具适配器，负责将 MCP Server 的工具桥接到 Agent 的工具系统。

    用法:
        adapter = MCPToolAdapter(mcp_manager, tool_registry)
        adapter.register_all_from("amap")  # 注册所有高德工具
    """

    def __init__(self, mcp_manager: MCPManager, registry: ToolRegistry) -> None:
        """初始化适配器。

        Args:
            mcp_manager: MCP Server 管理器
            registry: Agent 工具注册中心
        """
        self._manager = mcp_manager
        self._registry = registry

    def register_all_from(self, namespace: str) -> int:
        """从指定 namespace 的 MCP Server 注册所有工具到 ToolRegistry。

        MCP 工具名（如 maps_geo）会被转换为 LLM 可见的名称：
        {namespace}_{original_name}（如 amap_maps_geo）

        Args:
            namespace: MCP Server 命名空间

        Returns:
            成功注册的工具数量
        """
        all_tools = self._manager.get_all_tools()
        mcp_tools = all_tools.get(namespace, [])

        if not mcp_tools:
            logger.warning("namespace '%s' 下没有发现工具", namespace)
            return 0

        registered = 0
        for tool in mcp_tools:
            llm_name = f"{namespace}_{tool.name}"
            definition = self._convert_tool(llm_name, tool)
            executor = self._make_executor(namespace, tool.name)

            # 注册到 ToolRegistry
            self._registry.register_tool_definition(definition, executor)
            registered += 1
            logger.debug("注册 MCP 工具: %s → %s", tool.name, llm_name)

        logger.info("从 namespace '%s' 注册了 %d 个 MCP 工具", namespace, registered)
        return registered

    # ── 内部方法 ────────────────────────────────────────

    @staticmethod
    def _convert_tool(llm_name: str, tool: Tool) -> ToolDefinition:
        """将 MCP Tool 转换为 Agent 的 ToolDefinition。

        MCP Tool.inputSchema 是 JSON Schema 格式，需要平铺 properties
        和 required 到我们的 ToolParameterSchema。

        Args:
            llm_name: LLM 可见的工具名（含命名空间前缀）
            tool: MCP SDK 的 Tool 对象

        Returns:
            Agent 工具定义
        """
        schema = tool.inputSchema
        properties: dict[str, ToolParameterProperty] = {}

        if isinstance(schema, dict):
            props = schema.get("properties", {})
            required = schema.get("required", [])
        else:
            # inputSchema 也可能是 Pydantic 模型对象
            props = getattr(schema, "properties", {}) or {}
            required = getattr(schema, "required", []) or []

        if isinstance(props, dict):
            for pname, pinfo in props.items():
                ptype = "string"  # 默认
                pdesc = ""
                if isinstance(pinfo, dict):
                    ptype = pinfo.get("type", "string")
                    pdesc = pinfo.get("description", "")
                else:
                    ptype = getattr(pinfo, "type", "string") or "string"
                    pdesc = getattr(pinfo, "description", "") or ""
                properties[pname] = ToolParameterProperty(type=ptype, description=pdesc)

        if required and not isinstance(required, list):
            required = list(required)

        return ToolDefinition(
            name=llm_name,
            description=tool.description or tool.name,
            parameters=ToolParameterSchema(
                properties=properties,
                required=required if isinstance(required, list) else [],
            ),
        )

    def _make_executor(self, namespace: str, tool_name: str) -> Any:
        """创建异步执行器函数，桥接到 MCPManager.call_tool()。

        返回一个异步函数，接受关键字参数，内部调用 MCP Manager。

        Args:
            namespace: MCP Server 命名空间
            tool_name: MCP Server 端的工具名（不含前缀）

        Returns:
            异步执行器函数
        """

        async def executor(**kwargs: Any) -> str:
            """执行 MCP 工具调用，将结果转为字符串。"""
            try:
                result: CallToolResult = await self._manager.call_tool(
                    namespace, tool_name, kwargs
                )
                return self._format_result(result)
            except Exception as e:
                logger.exception("MCP 工具调用失败: %s.%s", namespace, tool_name)
                return f"MCP 工具 {namespace}_{tool_name} 调用失败: {e}"

        return executor

    @staticmethod
    def _format_result(result: CallToolResult) -> str:
        """将 MCP CallToolResult 转为 LLM 可读的字符串。

        MCP content 可能是 text 或 image 等类型，这里提取文本部分。
        """
        if result.isError:
            error_text = ""
            for item in result.content:
                if hasattr(item, "text"):
                    error_text += str(item.text)
            return f"工具返回错误: {error_text}"

        parts: list[str] = []
        for item in result.content:
            if hasattr(item, "text"):
                parts.append(str(item.text))
            elif hasattr(item, "data"):
                parts.append(str(item.data))

        if not parts:
            return "工具执行完成（无文本输出）"

        # 对于 JSON 文本，尝试美化
        combined = "\n".join(parts)
        if len(parts) == 1:
            try:
                parsed = json.loads(parts[0])
                return json.dumps(parsed, ensure_ascii=False, indent=2)
            except (json.JSONDecodeError, TypeError):
                pass
        return combined
