"""全局配置加载 — 合并 .env 和 YAML 配置文件。"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from .models import AppConfig, LLMConfig, MCPServerConfig, MCPServersConfig

# 项目根目录 = 当前工作目录（通常是 mcp-agent/）
PROJECT_ROOT = Path.cwd()

# 先加载 .env（如果存在），使环境变量在 pydantic-settings 读取前可用
_env_path = PROJECT_ROOT / ".env"
if _env_path.exists():
    load_dotenv(_env_path)


def _substitute_env_vars(value: Any) -> Any:
    """递归替换 YAML 值中的 ${VAR_NAME} 占位符。"""
    if isinstance(value, str):
        # 只替换 ${VAR_NAME} 格式，不替换 $VAR_NAME（避免误替换）
        return re.sub(
            r"\$\{(\w+)\}",
            lambda m: os.environ.get(m.group(1), m.group(0)),
            value,
        )
    if isinstance(value, dict):
        return {k: _substitute_env_vars(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_substitute_env_vars(item) for item in value]
    return value


def _load_yaml(filename: str) -> dict[str, Any]:
    """加载 YAML 文件并替换环境变量占位符。"""
    path = PROJECT_ROOT / "config" / filename
    if not path.exists():
        return {}
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    result = _substitute_env_vars(data)
    return result if isinstance(result, dict) else {}


class Settings(BaseSettings):
    """全局配置，从 .env 和 YAML 文件合并加载。"""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # === LLM 配置（从环境变量加载） ===
    deepseek_api_key: str = Field(default="", alias="DEEPSEEK_API_KEY")
    deepseek_base_url: str = Field(
        default="https://api.deepseek.com/v1", alias="DEEPSEEK_BASE_URL"
    )
    deepseek_model: str = Field(default="deepseek-chat", alias="DEEPSEEK_MODEL")

    # === 高德 MCP Server ===
    amap_api_key: str = Field(default="", alias="AMAP_API_KEY")
    amap_mcp_enabled: str = Field(default="false", alias="AMAP_MCP_ENABLED")
    amap_mcp_base_url: str = Field(
        default="https://mcp.amap.com/mcp", alias="AMAP_MCP_BASE_URL"
    )
    amap_mcp_namespace: str = Field(default="amap", alias="AMAP_MCP_NAMESPACE")
    amap_mcp_timeout_seconds: str = Field(
        default="30", alias="AMAP_MCP_TIMEOUT_SECONDS"
    )

    # === 可选覆盖 ===
    database_path: str = Field(default="", alias="DATABASE_PATH")
    log_dir: str = Field(default="", alias="LOG_DIR")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    max_loop_iterations: int = Field(default=20, alias="MAX_LOOP_ITERATIONS")
    tool_timeout: float = Field(default=30.0, alias="TOOL_TIMEOUT")
    approval_mode: str = Field(default="normal", alias="APPROVAL_MODE")

    @property
    def project_root(self) -> Path:
        return PROJECT_ROOT

    def get_llm_config(self) -> LLMConfig:
        """获取 LLM 配置。"""
        return LLMConfig(
            api_key=self.deepseek_api_key,
            base_url=self.deepseek_base_url,
            model=self.deepseek_model,
        )

    def get_app_config(self) -> AppConfig:
        """从 config/app.yaml 加载应用配置，环境变量可覆盖部分字段。"""
        data = _load_yaml("app.yaml")

        agent_data = data.get("agent", {})
        if "max_loop_iterations" not in agent_data:
            agent_data["max_loop_iterations"] = self.max_loop_iterations
        if "tool_timeout" not in agent_data:
            agent_data["tool_timeout"] = self.tool_timeout
        if "approval_mode" not in agent_data:
            agent_data["approval_mode"] = self.approval_mode

        logging_data = data.get("logging", {})
        if self.log_dir:
            logging_data["dir"] = self.log_dir
        if self.log_level and "level" not in logging_data:
            logging_data["level"] = self.log_level

        memory_data = data.get("memory", {})
        if self.database_path:
            memory_data["db_path"] = self.database_path

        app_config = AppConfig.model_validate(data)
        app_config.project_root = PROJECT_ROOT
        return app_config

    def get_mcp_config(self) -> MCPServersConfig:
        """从 config/mcp_servers.yaml 加载 MCP Server 配置。"""
        data = _load_yaml("mcp_servers.yaml")
        servers: dict[str, MCPServerConfig] = {}
        for key, cfg in data.get("servers", {}).items():
            servers[key] = MCPServerConfig.model_validate(cfg)
        return MCPServersConfig(servers=servers)


# 模块级单例（延迟初始化）
_settings: Settings | None = None


def get_settings() -> Settings:
    """获取 Settings 单例。"""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
