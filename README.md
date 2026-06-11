# mcp-agent

城市出行 AI Agent — 基于 MCP（Model Context Protocol）和 Function Calling 的智能出行助手。

## 功能

- 自然语言出行规划（驾车/步行/公交路线）
- 高德地图集成（地理编码、POI 搜索、路线规划）
- 多种出行方案比较
- CLI 交互式对话

## 快速开始

```bash
# 安装依赖
pip install -e ".[dev]"

# 检查环境
mcp-agent doctor

# 启动对话
mcp-agent chat
```

## 技术栈

- Python 3.12
- MCP (Model Context Protocol) SDK
- DeepSeek API（OpenAI 兼容）
- Typer + Rich（CLI）
- SQLite（数据存储）

## 项目结构

```
mcp-agent/
├── config/          # 配置文件
├── skills/          # Agent Skills
├── src/mcp_agent/   # 主包
├── tests/           # 测试
├── data/            # 运行时数据
└── logs/            # 日志
```

## 开发阶段

- [x] Phase 0：仓库和环境基线
- [ ] Phase 1：本地最小 Agent Loop
- [ ] Phase 2：Skill 系统
- [ ] Phase 3：高德 MCP 集成
- [ ] Phase 4：工程完善

## License

MIT
