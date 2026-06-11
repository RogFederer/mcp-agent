"""CLI 入口 — mcp-agent 命令行工具。"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from mcp_agent.config.settings import get_settings

# Windows 终端 UTF-8 编码修复（必须早于 Rich 初始化）
if sys.platform == "win32":
    os.environ.setdefault("PYTHONUTF8", "1")
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    except (AttributeError, OSError):
        pass

app = typer.Typer(
    name="mcp-agent",
    help="城市出行 AI Agent — 基于 MCP 和 Function Calling 的智能出行助手",
    no_args_is_help=True,
)

console = Console(force_terminal=True)


# ── 标记常量（避免 emoji 在 GBK 终端上乱码） ─────────────

OK = "[green]OK[/green]"
WARN = "[yellow]!![/yellow]"
FAIL = "[red]FAIL[/red]"


# ── doctor ──────────────────────────────────────────────


@app.command()
def doctor() -> None:
    """检查运行环境：Python、依赖、环境变量、目录、配置。"""
    console.print("[bold cyan]mcp-agent 环境诊断[/bold cyan]\n")

    settings = get_settings()
    all_ok = True

    # 1. Python 版本
    py_version = sys.version_info
    if py_version >= (3, 12):
        console.print(f"  {OK} Python {py_version.major}.{py_version.minor}.{py_version.micro}")
    else:
        console.print(f"  {FAIL} Python {py_version.major}.{py_version.minor} (需要 >= 3.12)")
        all_ok = False

    # 2. 关键依赖
    deps = {
        "mcp": "MCP SDK",
        "openai": "OpenAI SDK",
        "pydantic": "Pydantic",
        "httpx": "HTTPX",
        "typer": "Typer",
        "rich": "Rich",
        "aiosqlite": "aiosqlite",
        "tenacity": "Tenacity",
        "yaml": "PyYAML",
        "dotenv": "python-dotenv",
        "jsonschema": "jsonschema",
    }
    console.print("  [bold]依赖包:[/bold]")
    for module, label in deps.items():
        try:
            __import__(module)
            console.print(f"    {OK} {label}")
        except ImportError:
            console.print(f"    {FAIL} {label} — 未安装")
            all_ok = False

    # 3. 环境变量（脱敏）
    env_vars = {
        "DEEPSEEK_API_KEY": "DeepSeek API Key",
        "DEEPSEEK_BASE_URL": "DeepSeek Base URL",
        "DEEPSEEK_MODEL": "DeepSeek Model",
        "AMAP_API_KEY": "高德 API Key",
    }
    console.print("  [bold]环境变量:[/bold]")
    for var, label in env_vars.items():
        val = getattr(settings, var.lower(), None)
        if val:
            masked = val[:4] + "****" + val[-4:] if len(val) > 8 else "****"
            console.print(f"    {OK} {label} = {masked}")
        else:
            console.print(f"    {WARN}  {label} — 未设置")

    # 4. 目录
    dirs: list[tuple[Path, str]] = [
        (settings.project_root / "data", "data/"),
        (settings.project_root / "logs", "logs/"),
        (settings.project_root / "config", "config/"),
        (settings.project_root / "skills", "skills/"),
    ]
    console.print("  [bold]目录:[/bold]")
    for d, label in dirs:
        if d.exists():
            console.print(f"    {OK} {label}")
        else:
            console.print(f"    {FAIL} {label} — 不存在")
            all_ok = False

    # 5. 配置文件
    config_files = ["app.yaml", "mcp_servers.yaml"]
    console.print("  [bold]配置文件:[/bold]")
    for cf in config_files:
        p = settings.project_root / "config" / cf
        if p.exists():
            console.print(f"    {OK} config/{cf}")
        else:
            console.print(f"    {FAIL} config/{cf} — 不存在")
            all_ok = False

    # 6. MCP Server 配置
    try:
        mcp_config = settings.get_mcp_config()
        console.print("  [bold]MCP Servers:[/bold]")
        if mcp_config.servers:
            for name, cfg in mcp_config.servers.items():
                status = "[green]已启用[/green]" if cfg.enabled else "[dim]已禁用[/dim]"
                console.print(f"    {status}  {name} ({cfg.transport})")
        else:
            console.print("    [yellow]未配置任何 MCP Server[/yellow]")
    except Exception as e:
        console.print(f"    {FAIL} MCP 配置解析失败: {e}")
        all_ok = False

    # ── 总结 ──
    console.print("")
    if all_ok:
        console.print("[bold green]环境检查通过[/bold green]")
    else:
        console.print("[bold red]存在需要修复的问题[/bold red]")


# ── chat (占位) ─────────────────────────────────────────


@app.command()
def chat() -> None:
    """启动交互式对话。"""
    from mcp_agent.agent.runtime import AgentRuntime
    from mcp_agent.config.settings import get_settings
    from mcp_agent.ui.cli import ChatUI

    settings = get_settings()
    llm_config = settings.get_llm_config()

    # 检查 API Key
    if not llm_config.api_key:
        console.print(
            "\n[bold yellow]⚠ DEEPSEEK_API_KEY 未设置[/bold yellow]\n\n"
            "请按以下步骤配置：\n"
            "  1. 复制 .env.example 为 .env\n"
            "  2. 编辑 .env，填入你的 DeepSeek API Key\n"
            "     DEEPSEEK_API_KEY=sk-你的密钥\n"
            "  3. 重新运行 mcp-agent chat\n"
        )
        raise typer.Exit(code=1)

    # 初始化运行时
    app_config = settings.get_app_config()
    runtime = AgentRuntime(app_config)

    async def _init_and_run() -> None:
        try:
            await runtime.initialize()
        except Exception as e:
            console.print(f"[red]初始化失败: {e}[/red]")
            raise typer.Exit(code=1) from e

        ui = ChatUI(runtime)
        try:
            await ui.run()
        finally:
            await runtime.shutdown()

    try:
        asyncio.run(_init_and_run())
    except KeyboardInterrupt:
        console.print("\n[dim]已退出[/dim]")


# ── web ─────────────────────────────────────────────────


@app.command()
def web(
    host: str = "127.0.0.1",
    port: int = 8000,
    reload: bool = False,
) -> None:
    """启动 Web 聊天界面。"""
    import uvicorn

    settings = get_settings()
    llm_config = settings.get_llm_config()

    if not llm_config.api_key:
        console.print(
            "\n[bold yellow]⚠ DEEPSEEK_API_KEY 未设置[/bold yellow]\n"
        )
        raise typer.Exit(code=1)

    console.print("\n[bold cyan]mcp-agent Web UI[/bold cyan]")
    console.print(f"  地址: [underline]http://{host}:{port}[/underline]")
    console.print("  按 Ctrl+C 停止服务\n")

    uvicorn.run(
        "mcp_agent.web.server:app",
        host=host,
        port=port,
        reload=reload,
        log_level="info",
    )


# ── mcp 子命令组 (占位) ──────────────────────────────────

mcp_cmd = typer.Typer(name="mcp", help="MCP Server 管理", no_args_is_help=True)
app.add_typer(mcp_cmd)


@mcp_cmd.command("list")
def mcp_list() -> None:
    """列出配置的 MCP Servers。"""
    settings = get_settings()
    try:
        mcp_config = settings.get_mcp_config()
    except Exception as e:
        console.print(f"[red]读取 MCP 配置失败: {e}[/red]")
        return

    if not mcp_config.servers:
        console.print("[yellow]未配置任何 MCP Server[/yellow]")
        return

    table = Table(title="MCP Servers")
    table.add_column("名称", style="cyan")
    table.add_column("命名空间", style="green")
    table.add_column("传输方式")
    table.add_column("状态")
    table.add_column("URL/Command")

    for name, cfg in mcp_config.servers.items():
        status = "[green]已启用[/green]" if cfg.enabled else "[dim]已禁用[/dim]"
        addr = cfg.url or cfg.command
        table.add_row(name, cfg.namespace, cfg.transport, status, addr)

    console.print(table)


@mcp_cmd.command("test")
def mcp_test(name: str = typer.Argument(..., help="MCP Server 名称（如 amap）")) -> None:
    """测试某个 MCP Server 的连接和工具发现。"""
    from mcp_agent.mcp.client import MCPClient

    settings = get_settings()
    mcp_config = settings.get_mcp_config()

    if name not in mcp_config.servers:
        console.print(f"[red]未找到 MCP Server: {name}[/red]")
        all_names = list(mcp_config.servers.keys())
        if all_names:
            console.print(f"[dim]可用 Servers: {', '.join(all_names)}[/dim]")
        return

    cfg = mcp_config.servers[name]
    if not cfg.url:
        console.print(f"[red]{name}: URL 未配置[/red]")
        return

    console.print(f"[bold]测试 MCP Server: {name}[/bold]")
    console.print(f"  端点: {cfg.url}")
    console.print(f"  传输: {cfg.transport}")

    async def _test() -> None:
        client = MCPClient(
            url=cfg.url,
            timeout=cfg.timeout,
            server_name=cfg.name,
        )
        try:
            console.print("  [dim]连接中...[/dim]")
            async with client:
                console.print("  [green]连接成功[/green]")

                console.print("  [dim]发现工具...[/dim]")
                tools = await client.list_tools()
                console.print(f"  [green]发现 {len(tools)} 个工具[/green]")

                for t in tools:
                    params_count = 0
                    schema = t.inputSchema
                    if isinstance(schema, dict):
                        params_count = len(schema.get("properties", {}))
                    console.print(
                        f"    [cyan]{t.name}[/cyan] — {t.description} "
                        f"[dim]({params_count} 参数)[/dim]"
                    )

                console.print(f"\n[bold green]测试通过: {len(tools)} 个工具可用[/bold green]")

        except Exception as e:
            console.print(f"[red]测试失败: {e}[/red]")
            raise typer.Exit(code=1) from e

    try:
        asyncio.run(_test())
    except typer.Exit:
        raise
    except Exception:
        pass  # 错误已在 _test() 中打印


# ── skills 子命令组 (占位) ───────────────────────────────

skills_cmd = typer.Typer(name="skills", help="Skill 管理", no_args_is_help=True)
app.add_typer(skills_cmd)


@skills_cmd.command("list")
def skills_list() -> None:
    """列出所有可用 Skills。"""
    from mcp_agent.skills.registry import SkillRegistry

    settings = get_settings()
    skills_dir = settings.project_root / "skills"
    registry = SkillRegistry(skills_dir)
    loaded = registry.scan()

    if loaded == 0:
        console.print("[yellow]未找到任何 Skill[/yellow]")
        return

    table = Table(title=f"Skills ({loaded} 个)")
    table.add_column("名称", style="cyan")
    table.add_column("描述")
    table.add_column("版本")
    table.add_column("触发词", style="dim")

    for skill in registry.list_all():
        triggers = ", ".join(skill.meta.triggers[:5])
        if len(skill.meta.triggers) > 5:
            triggers += " ..."
        table.add_row(
            skill.meta.name,
            skill.meta.description,
            skill.meta.version,
            triggers,
        )

    console.print(table)


@skills_cmd.command("show")
def skills_show(name: str = typer.Argument(..., help="Skill 名称")) -> None:
    """显示某个 Skill 的完整内容。"""
    from mcp_agent.skills.registry import SkillRegistry

    settings = get_settings()
    skills_dir = settings.project_root / "skills"
    registry = SkillRegistry(skills_dir)
    registry.scan()

    skill = registry.get(name)
    if skill is None:
        console.print(f"[red]未找到 Skill: {name}[/red]")
        all_names = [s.meta.name for s in registry.list_all()]
        if all_names:
            console.print(f"[dim]可用 Skills: {', '.join(all_names)}[/dim]")
        return

    # 元数据
    console.print(f"\n[bold cyan]{skill.meta.name}[/bold cyan] v{skill.meta.version}")
    console.print(f"[dim]{skill.meta.description}[/dim]")
    console.print(f"触发词: {', '.join(skill.meta.triggers)}")
    console.print(f"依赖工具: {', '.join(skill.meta.required_tools) or '无'}")

    # 正文
    console.print("\n[bold]流程内容:[/bold]")
    console.print(skill.body or "(无内容)")


# ── session 子命令组 ────────────────────────────────────

session_cmd = typer.Typer(name="session", help="会话管理", no_args_is_help=True)
app.add_typer(session_cmd)


@session_cmd.command("list")
def session_list() -> None:
    """列出历史会话。"""
    from mcp_agent.memory.store import MemoryStore

    settings = get_settings()
    app_config = settings.get_app_config()
    db_path = app_config.resolve_path(app_config.memory.db_path)

    async def _list() -> None:
        store = MemoryStore(db_path)
        await store.open()
        try:
            sessions = await store.list_sessions()
            if not sessions:
                console.print("[dim]暂无历史会话[/dim]")
                return

            table = Table(title="历史会话")
            table.add_column("ID", style="cyan")
            table.add_column("标题")
            table.add_column("更新时间")
            table.add_column("Skill")

            for s in sessions:
                table.add_row(s.id, s.title or "(无标题)", s.updated_at[:19], s.active_skill or "-")

            console.print(table)
            console.print("\n[dim]使用 mcp-agent session resume <id> 恢复会话[/dim]")
        finally:
            await store.close()

    asyncio.run(_list())


@session_cmd.command("resume")
def session_resume(session_id: str = typer.Argument(..., help="会话 ID")) -> None:
    """恢复历史会话并继续对话。"""
    from mcp_agent.agent.runtime import AgentRuntime

    settings = get_settings()
    app_config = settings.get_app_config()

    async def _resume() -> None:
        runtime = AgentRuntime(app_config)
        await runtime.initialize()

        try:
            # 从 DB 加载消息
            messages = await runtime.load_session_messages(session_id)
            if not messages:
                console.print(f"[red]未找到会话 {session_id} 或会话无消息[/red]")
                return

            # 恢复 session
            session = runtime.new_session()
            for msg in messages:
                session.add_message(msg)
            runtime._session_id = session_id  # 沿用原会话 ID

            console.print(f"[green]已恢复会话 {session_id}，{len(messages)} 条消息[/green]")

            from mcp_agent.ui.cli import ChatUI
            ui = ChatUI(runtime)
            ui._session = session  # 注入恢复的 session
            await ui.run()
        finally:
            await runtime.shutdown()

    try:
        asyncio.run(_resume())
    except KeyboardInterrupt:
        console.print("\n[dim]已退出[/dim]")


@session_cmd.command("delete")
def session_delete(session_id: str = typer.Argument(..., help="会话 ID")) -> None:
    """删除指定会话。"""
    from mcp_agent.memory.store import MemoryStore

    settings = get_settings()
    app_config = settings.get_app_config()
    db_path = app_config.resolve_path(app_config.memory.db_path)

    async def _delete() -> None:
        store = MemoryStore(db_path)
        await store.open()
        try:
            await store.delete_session(session_id)
            console.print(f"[green]已删除会话 {session_id}[/green]")
        finally:
            await store.close()

    asyncio.run(_delete())


# ── config 子命令组 ──────────────────────────────────────

config_cmd = typer.Typer(name="config", help="配置管理", no_args_is_help=True)
app.add_typer(config_cmd)


@config_cmd.command("check")
def config_check() -> None:
    """检查配置文件是否完整。"""
    settings = get_settings()
    all_ok = True

    try:
        settings.get_app_config()
        console.print(f"{OK} config/app.yaml — 格式正确")
    except Exception as e:
        console.print(f"{FAIL} config/app.yaml — {e}")
        all_ok = False

    try:
        mcp_config = settings.get_mcp_config()
        console.print(f"{OK} config/mcp_servers.yaml — 格式正确")
        for name, cfg in mcp_config.servers.items():
            if cfg.enabled and not cfg.url and cfg.transport == "streamable-http":
                console.print(f"  {WARN}  {name}: 已启用但 URL 未配置")
    except Exception as e:
        console.print(f"{FAIL} config/mcp_servers.yaml — {e}")
        all_ok = False

    if all_ok:
        console.print("\n[bold green]配置文件检查通过[/bold green]")
    else:
        console.print("\n[bold red]配置文件存在问题[/bold red]")


# ── 入口 ─────────────────────────────────────────────────


def main() -> None:
    app()


if __name__ == "__main__":
    main()
