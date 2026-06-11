"""CLI 交互界面 — 基于 Rich 的对话渲染。"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel

if TYPE_CHECKING:
    from mcp_agent.agent.runtime import AgentRuntime

logger = logging.getLogger(__name__)


class ChatUI:
    """交互式对话界面。

    负责：
    - 欢迎信息和输入提示
    - 工具调用过程的实时展示
    - 最终回复的 Markdown 渲染
    - 优雅退出（Ctrl+C / /exit）
    """

    def __init__(self, runtime: AgentRuntime) -> None:
        """初始化对话界面。

        Args:
            runtime: 已初始化的 Agent 运行时
        """
        self._runtime = runtime
        self._console = Console()
        self._running = False
        self._session = runtime.new_session()

    async def run(self) -> None:
        """启动交互式对话循环（异步方法，需在事件循环中调用）。"""
        self._show_welcome()
        self._running = True

        while self._running:
            try:
                # 读取用户输入
                user_input = self._read_input()
                if user_input is None:
                    break

                if not user_input.strip():
                    continue

                # 处理内置命令
                if user_input.startswith("/"):
                    self._handle_command(user_input)
                    continue

                # 调用 Agent
                await self._process_message(user_input)

            except KeyboardInterrupt:
                self._console.print("\n[yellow]操作已取消[/yellow]")
                continue
            except Exception as e:
                logger.exception("对话循环异常")
                self._console.print(f"[red]发生错误: {e}[/red]")

        self._console.print("\n[dim]再见！[/dim]")

    def _show_welcome(self) -> None:
        """显示欢迎信息。"""
        self._console.print()
        self._console.print(
            Panel(
                "[bold cyan]mcp-agent[/bold cyan] — 城市出行助手\n"
                "[dim]输入 /help 查看命令，/exit 退出[/dim]",
                title="欢迎",
                border_style="cyan",
            )
        )
        try:
            tool_count = self._runtime.registry.tool_count
            tools = self._runtime.registry.list_tools()
            self._console.print(f"[dim]已加载 {tool_count} 个工具: {', '.join(tools)}[/dim]")
        except Exception:
            pass
        self._console.print()

    def _read_input(self) -> str | None:
        """读取用户输入，处理 EOF 和中断。

        Returns:
            用户输入字符串，EOF 时返回 None
        """
        try:
            return self._console.input("[bold green]你:[/bold green] ")
        except (EOFError, KeyboardInterrupt):
            return None

    def _handle_command(self, command: str) -> None:
        """处理内置命令（/help, /exit, /tools 等）。

        Args:
            command: 以 / 开头的命令字符串
        """
        cmd = command.strip().lower()

        if cmd in ("/exit", "/quit", "/q"):
            self._running = False
        elif cmd in ("/new", "/reset"):
            # 重置会话：保留旧 session 的 skill（如果已激活），清空消息历史
            old_skill = self._session.active_skill
            old_skill_content = self._session.active_skill_content
            self._session = self._runtime.new_session()
            self._session.active_skill = old_skill
            self._session.active_skill_content = old_skill_content
            self._console.print("[green]已开启新会话[/green]")
        elif cmd == "/history":
            msg_count = len(self._session.messages)
            if msg_count == 0:
                self._console.print("[dim]当前会话无历史消息[/dim]")
            else:
                self._console.print(f"[bold]会话历史 ({msg_count} 条消息):[/bold]")
                role_names = {"user": "你", "assistant": "助手", "system": "系统", "tool": "工具"}
                for i, msg in enumerate(self._session.messages, 1):
                    role_name = role_names.get(msg.role, msg.role)
                    preview = (msg.content or "")[:80]
                    if len(msg.content or "") > 80:
                        preview += "..."
                    self._console.print(f"  [dim]{i}.[/dim] [{role_name}] {preview}")
        elif cmd == "/help":
            self._console.print(
                Panel(
                    "[bold]可用命令:[/bold]\n"
                    "  /exit, /quit, /q  — 退出对话\n"
                    "  /new, /reset      — 开启新会话\n"
                    "  /history          — 查看当前会话历史\n"
                    "  /tools            — 列出可用工具\n"
                    "  /help             — 显示此帮助\n"
                    "  /clear            — 清除屏幕\n",
                    title="帮助",
                    border_style="dim",
                )
            )
        elif cmd == "/tools":
            try:
                tools = self._runtime.registry.list_tools()
                for t in tools:
                    self._console.print(f"  [cyan]{t}[/cyan]")
            except Exception as e:
                self._console.print(f"[red]{e}[/red]")
        elif cmd == "/clear":
            self._console.clear()
        else:
            self._console.print(f"[yellow]未知命令: {command}，输入 /help 查看可用命令[/yellow]")

    async def _process_message(self, user_input: str) -> None:
        """处理一条用户消息：流式调用 Agent，实时渲染。

        Args:
            user_input: 用户输入文本
        """
        self._console.print()
        buffer = ""

        # 使用 Live 实现逐 token 实时渲染
        with Live(
            Panel(Markdown("⏳"), title="[bold cyan]助手[/bold cyan]", border_style="cyan"),
            console=self._console,
            refresh_per_second=10,
            transient=False,
        ) as live:
            first_chunk = True
            async for chunk in self._runtime.chat_stream(user_input, self._session):
                if first_chunk:
                    buffer = ""
                    first_chunk = False
                buffer += chunk
                live.update(
                    Panel(
                        Markdown(buffer),
                        title="[bold cyan]助手[/bold cyan]",
                        border_style="cyan",
                    )
                )

            # 兜底：如果完全没有产出（如工具调用后无文本）
            if first_chunk:
                live.update(
                    Panel(
                        Markdown("(无文本输出)"),
                        title="[bold cyan]助手[/bold cyan]",
                        border_style="cyan",
                    )
                )

        self._console.print()
