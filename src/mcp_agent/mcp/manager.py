"""MCP 管理器 — 管理多个 MCP Server 的连接和工具调用。"""

from __future__ import annotations

import logging
from typing import Any

from mcp.types import CallToolResult, Tool

from mcp_agent.config.models import MCPServerConfig

from .client import MCPClient

logger = logging.getLogger(__name__)


class MCPManager:
    """MCP Server 管理器，负责多个 MCP Server 的连接生命周期。

    功能：
    - 启动/停止所有已启用的 MCP Server
    - 发现并汇总所有 Server 的工具
    - 按命名空间路由工具调用
    - 断线检测和健康状态查询

    用法:
        manager = MCPManager(servers_config)
        await manager.start()
        tools = manager.get_all_tools()  # dict[namespace, list[Tool]]
        result = await manager.call_tool("amap", "maps_geo", {...})
        await manager.stop()
    """

    def __init__(self, configs: dict[str, MCPServerConfig]) -> None:
        """初始化管理器。

        Args:
            configs: Server 名称 → MCPServerConfig 的映射
        """
        # name → (config, client) 映射
        self._clients: dict[str, tuple[MCPServerConfig, MCPClient]] = {}
        # namespace → server_name 映射
        self._namespace_map: dict[str, str] = {}
        # namespace → [Tool] 映射
        self._tools_cache: dict[str, list[Tool]] = {}

        for name, cfg in configs.items():
            if not cfg.enabled:
                logger.debug("跳过已禁用的 MCP Server: %s", name)
                continue
            url = cfg.url
            if not url:
                logger.warning("MCP Server URL 为空，跳过: %s", name)
                continue
            client = MCPClient(
                url=url,
                timeout=cfg.timeout,
                server_name=cfg.name,
            )
            self._clients[name] = (cfg, client)
            self._namespace_map[cfg.namespace] = name

    async def start(self) -> int:
        """启动所有已配置的 MCP Server（建立连接 + 初始化 + 发现工具）。

        Returns:
            成功启动的 Server 数量
        """
        started = 0
        for name, (cfg, client) in self._clients.items():
            try:
                await client.__aenter__()
                # 发现工具
                tools = await client.list_tools()
                self._tools_cache[cfg.namespace] = tools
                started += 1
                logger.info(
                    "MCP Server [%s] 启动成功，ns=%s，工具数=%d",
                    name, cfg.namespace, len(tools),
                )
            except Exception:
                logger.exception("MCP Server 启动失败: %s", name)
        logger.info("MCP 启动完成: %d/%d", started, len(self._clients))
        return started

    async def stop(self) -> None:
        """停止所有 MCP Server 连接。"""
        for name, (_cfg, client) in self._clients.items():
            try:
                await client.__aexit__(None, None, None)
                logger.debug("MCP Server 已停止: %s", name)
            except Exception:
                logger.exception("MCP Server 停止失败: %s", name)
        self._tools_cache.clear()

    def get_all_tools(self) -> dict[str, list[Tool]]:
        """获取所有 Server 的工具列表。

        Returns:
            namespace → 工具列表的映射
        """
        return dict(self._tools_cache)

    def is_healthy(self, namespace: str) -> bool:
        """检查指定 namespace 的 MCP Server 是否健康。"""
        server_name = self._namespace_map.get(namespace)
        if server_name is None:
            return False
        _, client = self._clients[server_name]
        return client.connected

    async def call_tool(
        self, namespace: str, tool_name: str, arguments: dict[str, Any]
    ) -> CallToolResult:
        """调用指定 namespace 下 MCP Server 的工具。

        Args:
            namespace: MCP Server 命名空间（如 "amap"）
            tool_name: 工具名（如 "maps_geo"，不含命名空间前缀）
            arguments: 工具参数

        Returns:
            MCP CallToolResult

        Raises:
            RuntimeError: namespace 对应的 Server 未找到或未连接
        """
        server_name = self._namespace_map.get(namespace)
        if server_name is None:
            raise RuntimeError(f"未找到 namespace '{namespace}' 对应的 MCP Server")

        _, client = self._clients.get(server_name, (None, None))
        if client is None or not client.connected:
            raise RuntimeError(
                f"MCP Server '{server_name}' (ns={namespace}) 未连接"
            )

        return await client.call_tool(tool_name, arguments)
