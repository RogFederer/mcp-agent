"""会话状态管理 — 追踪单次对话的运行状态。"""

from __future__ import annotations

from typing import Any

from mcp_agent.llm.models import Message


class SessionState:
    """单次对话的运行时状态。

    追踪消息历史、工具调用历史和循环控制信息。
    每个 chat 会话创建一个新实例。
    """

    def __init__(self) -> None:
        # 完整对话历史（包含 system prompt, 用户消息, 助手回复, 工具调用/结果）
        self.messages: list[Message] = []
        # 当前活跃的 Skill 名称，None 表示无 Skill
        self.active_skill: str | None = None
        # 当前活跃的 Skill 内容，用于注入到 system prompt
        self.active_skill_content: str | None = None
        # 循环计数器
        self.iteration: int = 0
        # 最近 N 次工具调用（用于重复检测）
        self._recent_tool_calls: list[str] = []

    def add_message(self, message: Message) -> None:
        """追加一条消息到历史。"""
        self.messages.append(message)

    def add_tool_call_record(self, tool_name: str, params: dict[str, Any]) -> None:
        """记录一次工具调用（用于重复检测）。

        保留最近 10 次调用的记录。
        """
        # 生成调用指纹：工具名 + 参数的规范表示
        fingerprint = f"{tool_name}:{sorted(params.items())}"
        self._recent_tool_calls.append(fingerprint)
        # 只保留最近 10 条
        if len(self._recent_tool_calls) > 10:
            self._recent_tool_calls.pop(0)

    def count_recent_duplicates(self, tool_name: str, params: dict[str, Any]) -> int:
        """检查最近调用中该工具+参数组合的出现次数。

        Args:
            tool_name: 工具名称
            params: 工具参数

        Returns:
            最近 10 次调用中相同指纹的出现次数
        """
        fingerprint = f"{tool_name}:{sorted(params.items())}"
        return self._recent_tool_calls.count(fingerprint)

    def reset_for_new_input(self, user_message: Message) -> None:
        """处理新一轮用户输入时的状态重置。

        保留 system prompt 和 skill 信息，重置迭代计数和调用记录。
        """
        # 保留 system 消息
        system_msgs = [m for m in self.messages if m.role == "system"]
        self.messages = system_msgs + [user_message]
        self.iteration = 0
        self._recent_tool_calls.clear()
