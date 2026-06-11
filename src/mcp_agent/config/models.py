"""配置数据模型 — 纯 Pydantic，不依赖文件加载。"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class ApprovalMode(StrEnum):
    """工具执行审批模式。"""

    NORMAL = "normal"
    STRICT = "strict"
    PERMISSIVE = "permissive"


class AgentConfig(BaseModel):
    """Agent 运行时配置。"""

    max_loop_iterations: int = Field(default=20, ge=1, le=100)
    tool_timeout: float = Field(default=30.0, ge=1.0, le=300.0)
    approval_mode: ApprovalMode = ApprovalMode.NORMAL


class LoggingConfig(BaseModel):
    """日志配置。"""

    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    dir: Path = Path("logs")


class MemoryConfig(BaseModel):
    """记忆/数据库配置。"""

    db_path: Path = Path("data/mcp_agent.db")
    max_session_messages: int = Field(default=100, ge=10, le=1000)


class AppConfig(BaseModel):
    """应用总配置。"""

    agent: AgentConfig = Field(default_factory=AgentConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    memory: MemoryConfig = Field(default_factory=MemoryConfig)

    # 项目根目录，用于解析相对路径
    project_root: Path = Field(default_factory=Path.cwd)

    def resolve_path(self, relative: Path) -> Path:
        """将相对路径转为基于项目根目录的绝对路径。"""
        if relative.is_absolute():
            return relative
        return (self.project_root / relative).resolve()


class LLMConfig(BaseModel):
    """LLM 连接配置。"""

    api_key: str
    base_url: str = "https://api.deepseek.com/v1"
    model: str = "deepseek-chat"
    fast_model: str = "deepseek-chat"


class MCPServerConfig(BaseModel):
    """单个 MCP Server 连接配置。"""

    enabled: bool = False
    name: str = ""
    transport: Literal["streamable-http", "stdio"] = "streamable-http"
    url: str = ""
    command: str = ""  # stdio 模式用
    args: list[str] = Field(default_factory=list)
    timeout: float = 30.0
    retry: int = 3
    namespace: str = ""


class MCPServersConfig(BaseModel):
    """所有 MCP Server 配置汇总。"""

    servers: dict[str, MCPServerConfig] = Field(default_factory=dict)

    @property
    def enabled_servers(self) -> dict[str, MCPServerConfig]:
        """只返回 enabled=True 的服务器。"""
        return {k: v for k, v in self.servers.items() if v.enabled}
