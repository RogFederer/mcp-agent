"""Skill 系统的 Pydantic 数据模型。"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field


class SkillMeta(BaseModel):
    """Skill 元数据 — 从 SKILL.md 的 YAML frontmatter 解析。"""

    name: str
    description: str = ""
    triggers: list[str] = Field(default_factory=list)
    required_tools: list[str] = Field(default_factory=list)
    version: str = "1.0"


class SkillContent(BaseModel):
    """Skill 完整内容 — 元数据 + 正文 + 引用文件。"""

    meta: SkillMeta
    body: str = ""  # SKILL.md 正文（去掉 frontmatter 后的 Markdown）
    path: Path = Field(default_factory=Path)  # Skill 目录路径

    @property
    def full_content(self) -> str:
        """获取 Skill 的完整文本（元数据摘要 + 正文），用于注入 LLM 上下文。"""
        lines = [
            f"## Skill: {self.meta.name}",
            f"描述: {self.meta.description}",
            f"版本: {self.meta.version}",
            "",
            self.body,
        ]
        return "\n".join(lines)
