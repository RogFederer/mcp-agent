"""测试 Skill 数据模型和 frontmatter 解析。"""

from __future__ import annotations

from pathlib import Path

from mcp_agent.skills.loader import SkillLoader
from mcp_agent.skills.models import SkillContent, SkillMeta


class TestSkillMeta:
    """SkillMeta 模型测试。"""

    def test_default_values(self) -> None:
        """默认值：triggers 和 required_tools 为空列表。"""
        meta = SkillMeta(name="test")
        assert meta.name == "test"
        assert meta.description == ""
        assert meta.triggers == []
        assert meta.required_tools == []
        assert meta.version == "1.0"

    def test_full_construction(self) -> None:
        """完整构造。"""
        meta = SkillMeta(
            name="test-skill",
            description="测试 Skill",
            triggers=["触发1", "触发2"],
            required_tools=["tool_a", "tool_b"],
            version="2.0",
        )
        assert meta.name == "test-skill"
        assert len(meta.triggers) == 2
        assert len(meta.required_tools) == 2
        assert meta.version == "2.0"


class TestSkillContent:
    """SkillContent 模型测试。"""

    def test_full_content(self) -> None:
        """full_content 属性正确拼接元数据和正文。"""
        meta = SkillMeta(name="test", description="测试")
        content = SkillContent(meta=meta, body="这是正文内容")
        full = content.full_content
        assert "Skill: test" in full
        assert "描述: 测试" in full
        assert "这是正文内容" in full


class TestFrontmatterParsing:
    """YAML frontmatter 解析测试。"""

    def test_valid_frontmatter(self, tmp_path: Path) -> None:
        """标准 frontmatter 格式。"""
        md = """---
name: test-skill
description: 测试
triggers:
  - 出行
  - 路线
required_tools:
  - tool_a
version: "1.0"
---

# 正文

这是正文内容。
"""
        skill_file = tmp_path / "SKILL.md"
        skill_file.write_text(md, encoding="utf-8")

        meta, body = SkillLoader._parse_frontmatter(skill_file)
        assert meta.name == "test-skill"
        assert meta.description == "测试"
        assert meta.triggers == ["出行", "路线"]
        assert meta.required_tools == ["tool_a"]
        assert meta.version == "1.0"
        assert "正文" in body
        assert "这是正文内容" in body

    def test_no_frontmatter(self, tmp_path: Path) -> None:
        """无 frontmatter 时，整个文件作为正文。"""
        md = """# 纯 Markdown 内容

没有任何 YAML frontmatter。
"""
        skill_file = tmp_path / "SKILL.md"
        skill_file.write_text(md, encoding="utf-8")

        meta, body = SkillLoader._parse_frontmatter(skill_file)
        assert meta.name == tmp_path.name  # 以目录名为 name
        assert meta.triggers == []
        assert "纯 Markdown 内容" in body

    def test_empty_triggers(self, tmp_path: Path) -> None:
        """triggers 为空列表。"""
        md = """---
name: no-trigger
description: 无触发词
triggers: []
---
正文
"""
        skill_file = tmp_path / "SKILL.md"
        skill_file.write_text(md, encoding="utf-8")

        meta, body = SkillLoader._parse_frontmatter(skill_file)
        assert meta.triggers == []
        assert meta.name == "no-trigger"

    def test_malformed_yaml(self, tmp_path: Path) -> None:
        """YAML 语法错误时降级处理，不崩溃。"""
        md = """---
name: bad
triggers: [unclosed
---
正文
"""
        skill_file = tmp_path / "SKILL.md"
        skill_file.write_text(md, encoding="utf-8")

        meta, body = SkillLoader._parse_frontmatter(skill_file)
        # 不应崩溃，至少有 name
        assert meta.name == "bad" or meta.name == tmp_path.name
        # 正文应能提取
        assert "正文" in body
