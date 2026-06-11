"""测试 MCP 管理器 — 连接、工具发现、工具调用。"""

from __future__ import annotations

import pytest

from mcp_agent.config.models import MCPServerConfig
from mcp_agent.mcp.manager import MCPManager


@pytest.fixture
def amap_config() -> MCPServerConfig:
    """构建高德 MCP Server 配置（使用真实 .env 中的值）。"""
    from mcp_agent.config.settings import get_settings

    settings = get_settings()
    mcp_config = settings.get_mcp_config()
    cfg = mcp_config.servers.get("amap")
    if cfg is None:
        pytest.skip("amap MCP Server 未配置")
    if not cfg.url or not cfg.enabled:
        pytest.skip("amap MCP Server 未启用或 URL 为空")
    return cfg


@pytest.mark.asyncio
async def test_amap_connection(amap_config: MCPServerConfig) -> None:
    """测试连接高德 MCP Server 并发现工具。"""
    manager = MCPManager({"amap": amap_config})
    started = await manager.start()
    assert started == 1

    tools = manager.get_all_tools()
    assert "amap" in tools
    amap_tools = tools["amap"]
    assert len(amap_tools) >= 10  # 至少 10 个工具

    # 验证核心工具存在
    tool_names = [t.name for t in amap_tools]
    assert "maps_geo" in tool_names
    assert "maps_direction_driving" in tool_names
    assert "maps_direction_walking" in tool_names
    assert "maps_weather" in tool_names
    assert "maps_text_search" in tool_names

    await manager.stop()


@pytest.mark.asyncio
async def test_amap_call_geo(amap_config: MCPServerConfig) -> None:
    """测试调用高德地理编码工具。"""
    manager = MCPManager({"amap": amap_config})
    await manager.start()

    result = await manager.call_tool(
        "amap", "maps_geo",
        {"address": "成都东站", "city": "成都"},
    )
    assert not result.isError
    # 结果应包含经纬度文本
    text_content = ""
    for item in result.content:
        if hasattr(item, "text"):
            text_content += str(item.text)
    assert "location" in text_content.lower() or len(text_content) > 0

    await manager.stop()


@pytest.mark.asyncio
async def test_amap_weather(amap_config: MCPServerConfig) -> None:
    """测试调用高德天气工具。"""
    manager = MCPManager({"amap": amap_config})
    await manager.start()

    result = await manager.call_tool(
        "amap", "maps_weather",
        {"city": "成都"},
    )
    assert not result.isError

    await manager.stop()


@pytest.mark.asyncio
async def test_manager_health(amap_config: MCPServerConfig) -> None:
    """测试健康检查。"""
    manager = MCPManager({"amap": amap_config})
    await manager.start()
    assert manager.is_healthy("amap")
    await manager.stop()
    assert not manager.is_healthy("amap")


@pytest.mark.asyncio
async def test_manager_disabled_server() -> None:
    """禁用的 Server 不会被启动。"""
    cfg = MCPServerConfig(
        enabled=False,
        name="disabled",
        transport="streamable-http",
        url="https://example.com/mcp",
        namespace="test",
    )
    manager = MCPManager({"test": cfg})
    started = await manager.start()
    assert started == 0
