# Phase 0 完成验证 — 仓库和环境基线

## 目标

建立完整的工程基础：Git 仓库、目录结构、配置系统、CLI 骨架和 `doctor` 诊断命令。

## 验收标准对照

| 标准 | 状态 | 说明 |
|------|------|------|
| `git status` 正确忽略文件 | ✅ | `.venv/` 未被追踪 |
| `mcp-agent doctor` 输出诊断报告 | ✅ | 所有检查项通过 |
| `ruff check src/` 无报错 | ✅ | All checks passed |
| 所有目录结构就位 | ✅ | 含全部 `__init__.py` |
| `import mcp_agent` 成功 | ✅ | 可编辑安装完成 |

## 实测命令与输出

### 1. Git 状态

```bash
$ git status
On branch master
No commits yet
Untracked files:
  .env.example
  .gitignore
  CLAUDE.md
  README.md
  config/
  docs/
  pyproject.toml
  requirements-dev.txt
  requirements.txt
  scripts/
  skills/
  src/
  tests/
```

`.venv/` 未被列出 = `.gitignore` 生效。

### 2. mcp-agent doctor

```
mcp-agent 环境诊断

  OK Python 3.12.10
  依赖包:
    OK MCP SDK
    OK OpenAI SDK
    OK Pydantic
    OK HTTPX
    OK Typer
    OK Rich
    OK aiosqlite
    OK Tenacity
    OK PyYAML
    OK python-dotenv
    OK jsonschema
  环境变量:
    !!  DeepSeek API Key — 未设置
    OK DeepSeek Base URL = http****m/v1
    OK DeepSeek Model = deep****chat
    !!  高德 API Key — 未设置
  目录:
    OK data/
    OK logs/
    OK config/
    OK skills/
  配置文件:
    OK config/app.yaml
    OK config/mcp_servers.yaml
  MCP Servers:
    已禁用  amap (streamable-http)

环境检查通过
```

### 3. mcp-agent mcp list

```
                          MCP Servers
┌──────┬──────────┬─────────────────┬────────┬─────────────────┐
│ 名称 │ 命名空间 │ 传输方式        │ 状态   │ URL/Command     │
├──────┼──────────┼─────────────────┼────────┼─────────────────┤
│ amap │ amap     │ streamable-http │ 已禁用 │ ${AMAP_MCP_URL} │
└──────┴──────────┴─────────────────┴────────┴─────────────────┘
```

### 4. mcp-agent config check

```
OK config/app.yaml — 格式正确
OK config/mcp_servers.yaml — 格式正确

配置文件检查通过
```

### 5. ruff check

```
All checks passed!
```

### 6. 导入验证

```
$ python -c "import mcp_agent; print('Import OK')"
Import OK
```

## 创建的文件清单

| 文件 | 用途 |
|------|------|
| `.gitignore` | Git 忽略规则 |
| `.env.example` | 环境变量模板 |
| `.vscode/settings.json` | VS Code 配置 |
| `pyproject.toml` | 项目元数据 + ruff/mypy/pytest |
| `README.md` | 项目说明 |
| `CLAUDE.md` | Claude Code 开发指引 |
| `config/app.yaml` | 应用配置 |
| `config/mcp_servers.yaml` | MCP Server 配置 |
| `data/.gitkeep` | 数据目录占位 |
| `logs/.gitkeep` | 日志目录占位 |
| `scripts/sync_skills.py` | Skill 同步脚本（占位） |
| `src/mcp_agent/__init__.py` | 包入口 |
| `src/mcp_agent/main.py` | CLI 入口（doctor, chat, mcp, skills, config） |
| `src/mcp_agent/config/__init__.py` | 配置子包 |
| `src/mcp_agent/config/models.py` | Pydantic 配置模型 |
| `src/mcp_agent/config/settings.py` | 配置加载器 |
| 13 个 `__init__.py` | 子包标识 |
| `tests/conftest.py` | 测试 fixtures |

## 遇到的问题与解决

1. **TOML 反斜杠转义**：`pyproject.toml` 中 `exclude = ["\.venv", ...]` 导致 TOML 解析失败。移除正则反斜杠，改用不带转义的排除列表。
2. **Windows 终端 GBK 编码乱码**：Rich 的 legacy Windows renderer 不支持 emoji 和中文字符。修复方案：
   - `os.environ.setdefault("PYTHONUTF8", "1")` 强制 UTF-8 模式
   - `sys.stdout.reconfigure(encoding="utf-8")` 重配标准输出
   - `Console(force_terminal=True)` 跳过 Win32 console API
   - 将 emoji 替换为纯文本标记（`[OK]`, `[FAIL]`, `[WARN]`）
3. **ruff UP042**：`class ApprovalMode(str, Enum)` 应改为 `StrEnum`（Python 3.12 原生支持）

## 遗留事项

- Git 尚未做首次 commit（等用户确认）
- `DEEPSEEK_API_KEY` 和 `AMAP_API_KEY` 未配置（Phase 1/3 才需要）
- `mypy src/` 未运行（待 Phase 1 有更多代码后再跑）
- 部分 CLI 命令（`chat`, `mcp test`, `skills *`）为占位实现
