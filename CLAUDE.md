# CLAUDE.md — mcp-agent 项目开发指引

## 项目概要

`mcp-agent` 是一个城市出行 AI Agent 练手项目，综合运用 Function Calling、MCP（Model Context Protocol）和 Agent Skill 三种技术。用户通过自然语言描述出行需求，Agent 调用高德地图完成地点搜索、路线规划等功能。

## 技术栈

- Python 3.12（虚拟环境：`.venv`，位于 D 盘）
- MCP SDK 1.27+（Streamable HTTP）
- DeepSeek API（OpenAI 兼容格式，通过 `openai` SDK 调用）
- Pydantic v2 + Pydantic Settings
- Typer + Rich（CLI）
- SQLite（aiosqlite）
- pytest + pytest-asyncio

## 目录约定

```
mcp-agent/               # 项目根目录（D:\AI_Agent\mcp-agent）
├── config/              # YAML 配置文件
├── skills/              # Agent Skill 定义（权威源）
├── src/mcp_agent/       # 主 Python 包（src layout）
├── tests/               # 测试（unit / integration / scenarios）
├── data/                # 运行时 SQLite 数据库（不提交 Git）
└── logs/                # 运行时日志（不提交 Git）
```

## 硬性约束

- **C 盘禁止写入**：项目代码、虚拟环境、数据、日志、缓存均在 D 盘
- **不删除 .venv**：虚拟环境已配置好，不要重建
- **密钥不进 Git**：API Key 通过 `.env` 加载，`.env` 在 `.gitignore` 中
- **路径使用 pathlib**：不用字符串拼接路径
- **配置文件允许 D 盘绝对路径**：但优先基于项目根目录推导
- **所有数据写入 D 盘项目目录内**：`data/` 和 `logs/`

## 编码规范

### 注释语言

- **注释使用中文**：所有模块、类、函数的 docstring 和行内注释使用中文
- 代码、变量名、函数名、命令使用英文
- 对外文档（README.md）使用中文

### 代码风格

- Python 3.12 类型注解（`list[str]` 而非 `List[str]`）
- 异步优先（网络和 MCP 操作使用 `async/await`）
- Pydantic 定义所有 Tool 输入输出，避免裸 dict 在模块间传递
- 每个模块单一职责，不过度抽象
- 错误信息应包含足够的调试上下文
- 日志包含调用链标识

### 测试要求

- **每完成一个功能模块，必须编写并运行对应测试**
- **测试通过后才算该模块完成**
- 测试文件位置：
  - 单元测试 → `tests/unit/test_<module>.py`
  - 集成测试 → `tests/integration/test_<component>.py`
  - 场景测试 → `tests/scenarios/test_<scenario>.py`
- 外部服务调用在测试中支持 Mock，避免消耗真实 API 配额
- 验证命令：
  ```bash
  ruff check src/          # 代码风格
  mypy src/                # 类型检查（仅 src）
  pytest tests/ -v         # 运行测试
  mcp-agent doctor         # 环境诊断
  ```

### Git 提交规范

- **每次代码更新后必须 git commit**，不累积多个改动再一次提交
- **commit message 不超过 25 字**，中文简洁描述改动内容
- 示例：`修复侧边栏会话覆盖问题`、`添加工具列表弹窗`
- 提交前确保 ruff check + mypy + pytest 全部通过

### 完成验证文档

**每个 Phase 完成后，必须创建 `docs/phase-X-verification.md`**，记录：

1. 该 Phase 的目标和验收标准
2. 每个命令的实测输出（截取关键部分）
3. 遇到的问题和解决方案
4. 待下一 Phase 处理的遗留事项

验证文档是 Phase 完成的门槛 — 没写验证文档的阶段不算完成。

## 三种技术的职责边界

| 技术 | 用途 | 示例 |
|------|------|------|
| Function Calling | 项目内部的确定性 Python 工具 | 时间计算、路线比较、方案校验 |
| MCP | 连接外部真实服务 | 高德地图的地理编码、POI 搜索、路线规划 |
| Skill | 任务流程和约束规则 | trip-planner 的出行规划步骤 |

判断原则：不为了用技术而重复封装，同一能力只在一个地方实现。

## 开发阶段

- Phase 0：仓库和环境基线 ← **当前阶段**
- Phase 1：本地最小 Agent Loop
- Phase 2：Skill 系统
- Phase 3：高德 MCP 集成
- Phase 4：工程完善

详见 `CLAUDE.md` 同目录下的计划文件。
