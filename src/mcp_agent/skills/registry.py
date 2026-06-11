"""Skill 注册中心 — 管理所有已加载的 Skill。"""

from __future__ import annotations

import logging
from pathlib import Path

from .loader import SkillLoader
from .models import SkillContent

logger = logging.getLogger(__name__)


class SkillRegistry:
    """Skill 注册中心，负责扫描、加载和查询 Skill。

    启动时调用 scan()，之后通过 get() 按名称获取 Skill。
    """

    def __init__(self, skills_dir: Path) -> None:
        """初始化注册中心。

        Args:
            skills_dir: skills/ 目录的绝对路径
        """
        self._loader = SkillLoader(skills_dir)
        # name → SkillContent 映射
        self._skills: dict[str, SkillContent] = {}

    def scan(self) -> int:
        """扫描 skills/ 目录，加载所有 Skill。

        Returns:
            成功加载的 Skill 数量
        """
        skill_dirs = self._loader.discover_skills()
        loaded = 0
        for sd in skill_dirs:
            content = self._loader.load_skill(sd)
            if content is not None:
                self._skills[content.meta.name] = content
                loaded += 1
                logger.info("已加载 Skill: %s (triggers=%s)",
                             content.meta.name, content.meta.triggers)
        logger.info("Skill 扫描完成，共加载 %d/%d 个", loaded, len(skill_dirs))
        return loaded

    def get(self, name: str) -> SkillContent | None:
        """按名称获取 Skill。"""
        return self._skills.get(name)

    def list_all(self) -> list[SkillContent]:
        """列出所有已注册的 Skill。"""
        return sorted(self._skills.values(), key=lambda s: s.meta.name)

    @property
    def count(self) -> int:
        """已注册 Skill 数量。"""
        return len(self._skills)
