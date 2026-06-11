"""测试 Skill 系统集成 — 扫描、加载、选择。"""

from __future__ import annotations

from pathlib import Path

from mcp_agent.skills.loader import SkillLoader
from mcp_agent.skills.registry import SkillRegistry
from mcp_agent.skills.selector import SkillSelector


def _create_skill_dir(base: Path, name: str, triggers: list[str]) -> Path:
    """在 base 下创建一个 Skill 目录，包含 SKILL.md。"""
    skill_dir = base / name
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        f"""---
name: {name}
description: Test skill {name}
triggers:
{chr(10).join(f'  - {t}' for t in triggers)}
version: "1.0"
---

# {name}

Body content for {name}.
""",
        encoding="utf-8",
    )
    return skill_dir


class TestSkillLoader:
    """SkillLoader 测试。"""

    def test_discover_empty(self, tmp_path: Path) -> None:
        """空目录返回空列表。"""
        loader = SkillLoader(tmp_path)
        assert loader.discover_skills() == []

    def test_discover_one(self, tmp_path: Path) -> None:
        """发现一个 Skill。"""
        _create_skill_dir(tmp_path, "test-skill", ["测试"])
        loader = SkillLoader(tmp_path)
        dirs = loader.discover_skills()
        assert len(dirs) == 1

    def test_ignore_dirs_without_skill_md(self, tmp_path: Path) -> None:
        """忽略不含 SKILL.md 的目录。"""
        (tmp_path / "not-a-skill").mkdir()
        _create_skill_dir(tmp_path, "valid-skill", ["触发"])
        loader = SkillLoader(tmp_path)
        dirs = loader.discover_skills()
        assert len(dirs) == 1
        assert dirs[0].name == "valid-skill"

    def test_load_skill_content(self, tmp_path: Path) -> None:
        """加载 Skill 内容正确。"""
        _create_skill_dir(tmp_path, "my-skill", ["出行", "路线"])
        loader = SkillLoader(tmp_path)
        content = loader.load_skill(tmp_path / "my-skill")
        assert content is not None
        assert content.meta.name == "my-skill"
        assert len(content.meta.triggers) == 2
        assert "Body content" in content.body

    def test_load_reference(self, tmp_path: Path) -> None:
        """加载引用文件。"""
        skill_dir = _create_skill_dir(tmp_path, "ref-skill", ["ref"])
        ref_dir = skill_dir / "references"
        ref_dir.mkdir()
        (ref_dir / "tools.md").write_text("Tool reference content", encoding="utf-8")

        loader = SkillLoader(tmp_path)
        content = loader.load_skill(skill_dir)
        assert content is not None

        ref = loader.load_reference(content, "tools.md")
        assert ref == "Tool reference content"

    def test_reference_not_found(self, tmp_path: Path) -> None:
        """引用文件不存在返回 None。"""
        skill_dir = _create_skill_dir(tmp_path, "ref-skill", ["ref"])
        loader = SkillLoader(tmp_path)
        content = loader.load_skill(skill_dir)
        assert content is not None
        assert loader.load_reference(content, "nonexistent.md") is None


class TestSkillRegistry:
    """SkillRegistry 测试。"""

    def test_scan_loads_all(self, tmp_path: Path) -> None:
        """scan() 加载所有 Skill。"""
        _create_skill_dir(tmp_path, "skill-a", ["A"])
        _create_skill_dir(tmp_path, "skill-b", ["B"])
        registry = SkillRegistry(tmp_path)
        count = registry.scan()
        assert count == 2
        assert registry.count == 2

    def test_get_by_name(self, tmp_path: Path) -> None:
        """按名称获取 Skill。"""
        _create_skill_dir(tmp_path, "target", ["目标"])
        registry = SkillRegistry(tmp_path)
        registry.scan()
        assert registry.get("target") is not None
        assert registry.get("nonexistent") is None

    def test_list_all_sorted(self, tmp_path: Path) -> None:
        """list_all() 按名称排序。"""
        _create_skill_dir(tmp_path, "z-skill", ["Z"])
        _create_skill_dir(tmp_path, "a-skill", ["A"])
        registry = SkillRegistry(tmp_path)
        registry.scan()
        names = [s.meta.name for s in registry.list_all()]
        assert names == ["a-skill", "z-skill"]


class TestSkillSelector:
    """SkillSelector 测试。"""

    def test_match_by_trigger(self, tmp_path: Path) -> None:
        """通过 trigger 关键词匹配。"""
        _create_skill_dir(tmp_path, "trip-planner", ["出行", "路线"])
        _create_skill_dir(tmp_path, "translator", ["翻译", "英语"])

        registry = SkillRegistry(tmp_path)
        registry.scan()
        selector = SkillSelector(registry)

        result = selector.select("帮我规划出行路线")
        assert result is not None
        assert result.meta.name == "trip-planner"

    def test_no_match(self, tmp_path: Path) -> None:
        """无匹配返回 None。"""
        _create_skill_dir(tmp_path, "trip-planner", ["出行"])

        registry = SkillRegistry(tmp_path)
        registry.scan()
        selector = SkillSelector(registry)

        assert selector.select("今天天气怎么样") is None

    def test_best_match_by_score(self, tmp_path: Path) -> None:
        """多个 Skill 部分匹配时选命中数最多的。"""
        _create_skill_dir(tmp_path, "skill-1", ["出行", "规划"])
        _create_skill_dir(tmp_path, "skill-2", ["出行"])

        registry = SkillRegistry(tmp_path)
        registry.scan()
        selector = SkillSelector(registry)

        # "出行规划" 命中 skill-1 两个 trigger ("出行", "规划")，skill-2 只有一个 ("出行")
        result = selector.select("出行规划")
        assert result is not None
        assert result.meta.name == "skill-1"

    def test_first_match_on_tie(self, tmp_path: Path) -> None:
        """命中数相同时返回第一个（按名称排序）。"""
        _create_skill_dir(tmp_path, "aaa", ["出行"])
        _create_skill_dir(tmp_path, "bbb", ["出行"])

        registry = SkillRegistry(tmp_path)
        registry.scan()
        selector = SkillSelector(registry)

        result = selector.select("出行")
        assert result is not None
        assert result.meta.name == "aaa"  # 字母序第一个
