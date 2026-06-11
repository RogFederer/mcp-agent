"""MCP 客户端 — 封装单个 MCP Server 的 Streamable HTTP 连接。

使用官方 MCP SDK 的 streamablehttp_client 建立连接，
通过 ClientSession 进行 tools/list 和 tools/call 操作。
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult, Tool
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)


class MCPClient:
    """单个 MCP Server 的 Streamable HTTP 客户端。

    封装连接生命周期管理（初始化、工具发现、调用）。
    作为 async context manager 使用以保持长连接。

    用法:
        client = MCPClient("https://mcp.amap.com/mcp?key=xxx")
        async with client:
            tools = await client.list_tools()
            result = await client.call_tool("maps_geo", {"address": "北京"})
    """

    def __init__(
        self,
        url: str,
        timeout: float = 30.0,
        server_name: str = "",
    ) -> None:
        """初始化 MCP 客户端。

        Args:
            url: MCP Server 的 Streamable HTTP 端点（含认证参数）
            timeout: HTTP 请求超时（秒）
            server_name: Server 名称（仅用于日志）
        """
        self._url = url
        self._timeout = timeout
        self._server_name = server_name
        self._session: ClientSession | None = None
        self._tools: list[Tool] = []
        self._connected = False

    @property
    def connected(self) -> bool:
        """是否已连接并初始化。"""
        return self._connected

    @property
    def tool_count(self) -> int:
        """已发现的工具数量。"""
        return len(self._tools)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        reraise=True,
    )
    async def _connect(self) -> None:
        """建立连接（带自动重试）。"""
        http_client = httpx.AsyncClient(timeout=self._timeout)
        self._http_context = streamable_http_client(
            self._url,
            http_client=http_client,
        )
        read, write, _get_session_id = await self._http_context.__aenter__()
        self._session = ClientSession(read, write)
        await self._session.__aenter__()
        await self._session.initialize()

    async def __aenter__(self) -> MCPClient:
        """进入上下文：建立 Streamable HTTP 连接 + 初始化会话。"""
        await self._connect()
        self._connected = True
        logger.info("MCP 已连接: %s", self._server_name or self._url)
        return self

    async def __aexit__(self, *args: Any) -> None:
        """退出上下文：关闭会话和 HTTP 连接。"""
        self._connected = False
        try:
            if self._session is not None:
                await self._session.__aexit__(*args)
        except Exception:
            logger.exception("关闭 MCP 会话时出错")
        try:
            await self._http_context.__aexit__(*args)
        except Exception:
            logger.exception("关闭 MCP HTTP 连接时出错")
        logger.info("MCP 已断开: %s", self._server_name or self._url)

    async def list_tools(self) -> list[Tool]:
        """调用 tools/list 获取 MCP Server 提供的工具列表。

        Returns:
            MCP Tool 对象列表（name, description, inputSchema）
        """
        if not self._connected or self._session is None:
            raise RuntimeError("MCP 客户端未连接")

        logger.debug("获取工具列表: %s", self._server_name)
        result = await self._session.list_tools()
        self._tools = list(result.tools)
        logger.info(
            "%s: 发现 %d 个工具",
            self._server_name or "MCP Server",
            len(self._tools),
        )
        for t in self._tools:
            logger.debug("  - %s: %s", t.name, t.description)
        return self._tools

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> CallToolResult:
        """调用 MCP 工具。

        Args:
            name: MCP Server 端的工具名（如 "maps_geo"）
            arguments: 工具参数字典

        Returns:
            MCP CallToolResult（包含 content 和 isError）
        """
        if not self._connected or self._session is None:
            raise RuntimeError("MCP 客户端未连接")

        logger.debug("调用 MCP 工具: %s, params=%s", name, arguments)
        result = await self._session.call_tool(name, arguments)
        logger.debug("MCP 工具返回: %s, isError=%s", name, result.isError)
        return result
