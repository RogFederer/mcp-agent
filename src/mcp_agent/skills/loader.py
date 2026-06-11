"""Skill 加载器 — 解析 skills/ 目录下的 SKILL.md 文件。"""

from __future__ import annotations

import logging
from pathlib import Path

import yaml

from .models import SkillContent, SkillMeta

logger = logging.getLogger(__name__)


class SkillLoader:
    """Skill 文件加载器。

    负责：
    - 扫描 skills/ 目录发现所有 Skill
    - 解析 SKILL.md 的 YAML frontmatter
    - 加载 references/ 目录下的引用文件（按需）
    """

    def __init__(self, skills_dir: Path) -> None:
        """初始化加载器。

        Args:
            skills_dir: skills/ 目录的绝对路径
        """
        self._skills_dir = Path(skills_dir)
        if not self._skills_dir.exists():
            logger.warning("Skills 目录不存在: %s", self._skills_dir)

    def discover_skills(self) -> list[Path]:
        """扫描 skills/ 目录，返回所有包含 SKILL.md 的子目录路径。"""
        if not self._skills_dir.exists():
            return []

        skill_dirs: list[Path] = []
        for item in self._skills_dir.iterdir():
            if item.is_dir() and (item / "SKILL.md").exists():
                skill_dirs.append(item)
        logger.debug("发现 %d 个 Skill 目录", len(skill_dirs))
        return sorted(skill_dirs)

    def load_skill(self, skill_dir: Path) -> SkillContent | None:
        """加载单个 Skill 目录。

        Args:
            skill_dir: Skill 子目录路径

        Returns:
            SkillContent 对象，解析失败时返回 None
        """
        skill_file = skill_dir / "SKILL.md"
        if not skill_file.exists():
            logger.warning("Skill 文件不存在: %s", skill_file)
            return None

        try:
            meta, body = self._parse_frontmatter(skill_file)
            return SkillContent(meta=meta, body=body, path=skill_dir)
        except Exception:
            logger.exception("解析 Skill 失败: %s", skill_file)
            return None

    def load_reference(self, skill: SkillContent, ref_name: str) -> str | None:
        """加载 Skill 的引用文件。

        Args:
            skill: 已加载的 Skill
            ref_name: references/ 下的文件名（如 "amap_tools.md"）

        Returns:
            文件内容，不存在时返回 None
        """
        ref_path = skill.path / "references" / ref_name
        if not ref_path.exists():
            logger.warning("引用文件不存在: %s", ref_path)
            return None
        return ref_path.read_text(encoding="utf-8")

    # ── 内部方法 ────────────────────────────────────────

    @staticmethod
    def _parse_frontmatter(filepath: Path) -> tuple[SkillMeta, str]:
        """解析 SKILL.md 的 YAML frontmatter。

        格式：以 --- 开头和结尾的 YAML 块，后面是 Markdown 正文。

        Args:
            filepath: SKILL.md 文件路径

        Returns:
            (SkillMeta, body) 元组
        """
        raw = filepath.read_text(encoding="utf-8")
        lines = raw.split("\n")

        # 检查是否以 --- 开头
        if not lines or lines[0].strip() != "---":
            # 无 frontmatter，整篇作为正文
            return SkillMeta(name=filepath.parent.name), raw

        # 找第二个 --- 的位置
        end_idx = 1
        while end_idx < len(lines) and lines[end_idx].strip() != "---":
            end_idx += 1

        if end_idx >= len(lines):
            # 格式异常，全部作为正文
            return SkillMeta(name=filepath.parent.name), raw

        # 解析 YAML 部分
        yaml_text = "\n".join(lines[1:end_idx])
        try:
            yaml_data = yaml.safe_load(yaml_text) or {}
        except yaml.YAMLError as e:
            logger.warning("YAML frontmatter 解析失败: %s", e)
            yaml_data = {}

        meta = SkillMeta(
            name=yaml_data.get("name", filepath.parent.name),
            description=yaml_data.get("description", ""),
            triggers=yaml_data.get("triggers", []),
            required_tools=yaml_data.get("required_tools", []),
            version=yaml_data.get("version", "1.0"),
        )

        # 正文 = --- 之后的内容
        body = "\n".join(lines[end_idx + 1:]).strip()
        return meta, body
