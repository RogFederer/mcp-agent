"""Agent 运行时 — 组装所有组件并提供统一的对话接口。"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator

from mcp_agent.config.models import AppConfig
from mcp_agent.config.settings import get_settings
from mcp_agent.llm.adapter import LLMAdapter
from mcp_agent.llm.deepseek import DeepSeekAdapter
from mcp_agent.llm.models import (
    FunctionCall,
    Message,
    ToolCall,
    ToolParameterProperty,
    ToolParameterSchema,
)
from mcp_agent.mcp.adapter import MCPToolAdapter
from mcp_agent.mcp.manager import MCPManager
from mcp_agent.memory.models import MessageRecord
from mcp_agent.memory.store import MemoryStore
from mcp_agent.skills.registry import SkillRegistry
from mcp_agent.skills.selector import SkillSelector
from mcp_agent.tools.executor import LocalToolExecutor
from mcp_agent.tools.models import LocalTool
from mcp_agent.tools.registry import ToolRegistry, ToolRouter

from .loop import AgentLoop
from .session import SessionState

logger = logging.getLogger(__name__)


class AgentRuntime:
    """Agent 运行时 — 项目顶层入口。

    负责：
    1. 初始化 LLM 适配器、工具注册中心、执行器
    2. 注册内置本地工具 + MCP 工具
    3. 扫描并加载 Skill
    4. 提供统一的 chat() 接口（含 Skill 自动匹配）
    5. 管理会话状态
    """

    def __init__(self, config: AppConfig) -> None:
        """初始化 Agent 运行时。

        Args:
            config: 应用配置
        """
        self._config = config
        self._llm: LLMAdapter | None = None
        self._registry: ToolRegistry | None = None
        self._router: ToolRouter | None = None
        self._executor: LocalToolExecutor | None = None
        self._loop: AgentLoop | None = None
        self._session: SessionState | None = None
        self._skill_registry: SkillRegistry | None = None
        self._skill_selector: SkillSelector | None = None
        self._mcp_manager: MCPManager | None = None
        self._memory: MemoryStore | None = None
        self._session_id: str | None = None  # 当前持久化会话 ID

    async def initialize(self) -> None:
        """初始化所有组件。

        调用顺序：
        1. 创建 LLM 适配器
        2. 创建工具注册中心和路由器
        3. 注册内置本地工具
        4. 创建工具执行器
        5. 启动 MCP Server 并注册工具
        6. Skill 系统
        7. 创建 Agent Loop
        """
        logger.info("初始化 AgentRuntime...")

        # 1. LLM 适配器
        self._llm = DeepSeekAdapter()

        # 2. 工具注册中心
        self._registry = ToolRegistry()
        self._router = ToolRouter(self._registry)

        # 3. 注册内置本地工具
        self._register_builtin_tools()

        # 4. 工具执行器
        self._executor = LocalToolExecutor(
            tool_timeout=self._config.agent.tool_timeout
        )

        # 5. MCP Server 连接和工具注册
        mcp_tool_count = await self._init_mcp_servers()

        # 5.5 记忆存储
        db_path = self._config.resolve_path(self._config.memory.db_path)
        self._memory = MemoryStore(db_path)
        await self._memory.open()

        # 6. Skill 系统
        skills_dir = self._config.project_root / "skills"
        self._skill_registry = SkillRegistry(skills_dir)
        skill_count = self._skill_registry.scan()
        self._skill_selector = SkillSelector(self._skill_registry)

        # 7. Agent Loop
        self._loop = AgentLoop(
            llm_adapter=self._llm,
            tool_router=self._router,
            executor=self._executor,
            max_iterations=self._config.agent.max_loop_iterations,
        )

        logger.info(
            "AgentRuntime 初始化完成，工具=%d (本地) + %d (MCP)，Skill=%d",
            self._registry.tool_count - mcp_tool_count,
            mcp_tool_count,
            skill_count,
        )

    def new_session(self) -> SessionState:
        """创建新的会话状态。"""
        return SessionState()

    async def chat(self, user_input: str, session: SessionState | None = None) -> str:
        """处理单次用户输入并返回回复。

        如果传入已有的 session，消息历史会跨轮累积，
        实现上下文连续性。不传则新建独立会话。

        Args:
            user_input: 用户输入文本
            session: 已有的会话状态，None 则新建

        Returns:
            Agent 的文本回复
        """
        if self._loop is None:
            raise RuntimeError("AgentRuntime 尚未初始化，请先调用 initialize()")

        if session is None:
            session = SessionState()

        # 只在首轮（无消息历史）时匹配 Skill
        if not session.messages and self._skill_selector is not None:
            skill = self._skill_selector.select(user_input)
            if skill is not None:
                session.active_skill = skill.meta.name
                session.active_skill_content = skill.full_content
                logger.info("已激活 Skill: %s", skill.meta.name)

        self._session = session
        result = await self._loop.run(user_input, session)
        # 后台自动保存
        await self._auto_save()
        return result

    async def chat_stream(
        self, user_input: str, session: SessionState | None = None
    ) -> AsyncGenerator[str, None]:
        """流式版本 chat() — 逐文本块产出回复。

        Args:
            user_input: 用户输入文本
            session: 已有的会话状态

        Yields:
            文本增量片段
        """
        if self._loop is None:
            raise RuntimeError("AgentRuntime 尚未初始化，请先调用 initialize()")

        if session is None:
            session = SessionState()

        if not session.messages and self._skill_selector is not None:
            skill = self._skill_selector.select(user_input)
            if skill is not None:
                session.active_skill = skill.meta.name
                session.active_skill_content = skill.full_content

        self._session = session
        async for chunk in self._loop.run_stream(user_input, session):
            yield chunk
        await self._auto_save()

    async def _auto_save(self) -> None:
        """后台自动保存当前会话。"""
        try:
            if self._memory is not None and self._session is not None:
                await self.save_current_session()
        except Exception:
            logger.exception("自动保存会话失败")

    async def generate_title(self, first_message: str) -> str:
        """用 LLM 为对话生成简短标题。

        Args:
            first_message: 第一条用户消息

        Returns:
            生成的中文标题（不超过 15 字）
        """
        if self._llm is None:
            return "新对话"
        try:
            msgs = [
                Message.system(
                    "你是一个标题生成器。根据用户的第一条消息，生成一个简短的对话标题。"
                    "要求：10个字以内，只输出标题本身，不要加引号或额外说明。"
                ),
                Message.user(first_message[:200]),
            ]
            response = await self._llm.chat(msgs)  # 无工具，纯文本
            title = (response.content or "").strip().strip("\"'").strip()
            return title[:30] or "新对话"
        except Exception:
            logger.exception("生成标题失败")
            return "新对话"

    @property
    def registry(self) -> ToolRegistry:
        """工具注册中心（供 CLI 等外部组件查询）。"""
        if self._registry is None:
            raise RuntimeError("AgentRuntime 尚未初始化")
        return self._registry

    @property
    def skill_registry(self) -> SkillRegistry:
        """Skill 注册中心（供 CLI 等外部组件查询）。"""
        if self._skill_registry is None:
            raise RuntimeError("AgentRuntime 尚未初始化")
        return self._skill_registry

    @property
    def mcp_manager(self) -> MCPManager | None:
        """MCP 管理器（供 CLI mcp test 等外部查询）。"""
        return self._mcp_manager

    async def shutdown(self) -> None:
        """关闭 Agent 运行时，释放 MCP 连接等资源。"""
        if self._mcp_manager is not None:
            await self._mcp_manager.stop()
        if self._llm is not None:
            await self._llm.close()
        if self._memory is not None:
            await self._memory.close()

    # ── 会话持久化 ──────────────────────────────────────

    @property
    def memory(self) -> MemoryStore | None:
        """记忆存储。"""
        return self._memory

    async def save_current_session(self, title: str = "") -> str:
        """保存当前会话到 SQLite。

        Returns:
            会话 ID
        """
        if self._memory is None or self._session is None:
            return ""

        # 首次保存时创建会话记录，自动生成标题
        if self._session_id is None:
            if not title or title == "新对话":
                first_user = next(
                    (m.content for m in self._session.messages if m.role == "user"),
                    "",
                )
                if first_user:
                    title = await self.generate_title(first_user)
            session = await self._memory.create_session(
                title=title or "新对话",
                skill=self._session.active_skill,
            )
            self._session_id = session.id
        else:
            # 如果标题还是默认值，尝试用已有的用户消息重新生成
            if not title:
                existing = await self._memory.get_session(self._session_id)
                if existing and (not existing.title or existing.title == "新对话"):
                    first_user = next(
                        (m.content for m in self._session.messages if m.role == "user"),
                        "",
                    )
                    if first_user:
                        title = await self.generate_title(first_user)
            await self._memory.update_session(self._session_id, title or None)

        # 清除旧消息并重新写入最新状态
        assert self._session_id is not None
        await self._memory.delete_messages(self._session_id)
        for msg in self._session.messages:
            tc_json = None
            if msg.tool_calls:
                tc_json = json.dumps(
                    [{"id": t.id, "name": t.function.name, "args": t.function.arguments}
                     for t in msg.tool_calls],
                    ensure_ascii=False,
                )
            await self._memory.save_message(
                MessageRecord(
                    session_id=self._session_id,
                    role=msg.role,
                    content=msg.content,
                    tool_calls_json=tc_json,
                    tool_call_id=msg.tool_call_id,
                )
            )
        return self._session_id

    async def load_session_messages(self, session_id: str) -> list[Message]:
        """从数据库恢复会话的消息列表。"""
        if self._memory is None:
            return []
        records = await self._memory.load_messages(session_id)
        messages: list[Message] = []
        for r in records:
            tool_calls = None
            if r.tool_calls_json:
                try:
                    tc_data = json.loads(r.tool_calls_json)
                    tool_calls = [
                        ToolCall(
                            id=t["id"],
                            function=FunctionCall(name=t["name"], arguments=t.get("args", {})),
                        )
                        for t in tc_data
                    ]
                except (json.JSONDecodeError, KeyError):
                    pass
            messages.append(Message(
                role=r.role,  # type: ignore[arg-type]
                content=r.content,
                tool_calls=tool_calls,
                tool_call_id=r.tool_call_id,
            ))
        return messages

    async def _init_mcp_servers(self) -> int:
        """初始化 MCP Server 连接并注册工具。

        Returns:
            成功注册的 MCP 工具总数
        """
        settings = get_settings()
        mcp_config = settings.get_mcp_config()
        enabled = mcp_config.enabled_servers

        if not enabled:
            logger.info("没有启用的 MCP Server")
            return 0

        self._mcp_manager = MCPManager(enabled)
        started = await self._mcp_manager.start()

        if started == 0:
            logger.warning("所有 MCP Server 启动失败")
            return 0

        # 通过适配器注册工具到 ToolRegistry
        assert self._registry is not None
        adapter = MCPToolAdapter(self._mcp_manager, self._registry)

        total = 0
        for namespace in self._mcp_manager.get_all_tools():
            count = adapter.register_all_from(namespace)
            total += count
        return total

    def _register_builtin_tools(self) -> None:
        """注册 Phase 1 的内置本地工具。"""
        assert self._registry is not None

        from mcp_agent.tools.local.time_utils import (
            calculate_departure_time,
            compare_travel_times,
        )

        # 最晚出发时间计算
        self._registry.register_local(
            LocalTool(
                name="calculate_departure_time",
                description="根据最晚到达时间和行程耗时，计算建议的最晚出发时间，预留缓冲时间应对延误",
                parameters=ToolParameterSchema(
                    properties={
                        "arrival_deadline": ToolParameterProperty(
                            type="string",
                            description="最晚到达时间，ISO 8601 格式，如 '2026-06-11T09:00:00'",
                        ),
                        "travel_duration_minutes": ToolParameterProperty(
                            type="number",
                            description="行程预计耗时（分钟）",
                        ),
                        "buffer_minutes": ToolParameterProperty(
                            type="number",
                            description="缓冲时间（分钟），默认 15",
                        ),
                    },
                    required=["arrival_deadline", "travel_duration_minutes"],
                ),
                func=calculate_departure_time,
            )
        )

        # 路线耗时比较
        self._registry.register_local(
            LocalTool(
                name="compare_travel_times",
                description=(
                    "比较多条路线的预计耗时，按从快到慢排序。"
                    "输入为一个路线列表，每项包含 name 和 duration_minutes"
                ),
                parameters=ToolParameterSchema(
                    properties={
                        "routes": ToolParameterProperty(
                            type="array",
                            description=(
                                "路线列表，每项含 name（路线名称）"
                                "和 duration_minutes（耗时分钟数）"
                            ),
                        ),
                    },
                    required=["routes"],
                ),
                func=compare_travel_times,
            )
        )
