"""Skill 选择器 — 根据用户输入匹配合适的 Skill。"""

from __future__ import annotations

import logging

from .models import SkillContent
from .registry import SkillRegistry

logger = logging.getLogger(__name__)


class SkillSelector:
    """Skill 选择器，基于关键词匹配用户意图。

    第一阶段使用简单的 trigger 关键词匹配。
    后续可扩展为 LLM 语义匹配或其他高级策略。
    """

    def __init__(self, registry: SkillRegistry) -> None:
        """初始化选择器。

        Args:
            registry: Skill 注册中心
        """
        self._registry = registry

    def select(self, user_input: str) -> SkillContent | None:
        """根据用户输入选择最匹配的 Skill。

        匹配策略：
        1. 遍历所有 Skill 的 triggers 关键词列表
        2. 对用户输入做大小写不敏感匹配
        3. 返回第一个匹配到的 Skill（按注册顺序）
        4. 如果一个 Skill 有多个 trigger 命中，优先选命中数最多的

        Args:
            user_input: 用户输入文本

        Returns:
            匹配到的 SkillContent，无匹配时返回 None
        """
        user_lower = user_input.lower()

        best_match: SkillContent | None = None
        best_score = 0

        for skill in self._registry.list_all():
            triggers = skill.meta.triggers
            if not triggers:
                continue

            # 计算命中数
            score = sum(1 for t in triggers if t.lower() in user_lower)
            if score > best_score:
                best_score = score
                best_match = skill

        if best_match:
            logger.info("Skill 匹配成功: %s (score=%d, triggers=%s)",
                         best_match.meta.name, best_score, best_match.meta.triggers)
        else:
            logger.debug("未匹配到 Skill")

        return best_match
