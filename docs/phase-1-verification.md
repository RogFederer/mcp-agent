# Phase 1 完成验证 — 本地最小 Agent Loop

## 目标

实现 DeepSeek Tool Calling 闭环：LLM 适配器 → 工具注册 → Agent Loop → CLI Chat。不涉及 MCP。

## 验收标准对照

| 标准 | 状态 | 说明 |
|------|------|------|
| `mcp-agent chat` 可交互对话 | ✅ | API Key 未设置时显示配置指引 |
| 模型能调用本地工具 | ✅ | Mock 测试验证 tool call → execute → return |
| 多轮 Tool Calling 正常 | ✅ | 3 轮工具调用测试通过 |
| 达到最大循环次数终止 | ✅ | LoopLimitReachedError 正确抛出 |
| 重复工具调用检测 | ✅ | DuplicateToolCallError 正确抛出 |
| ruff check 无报错 | ✅ | All checks passed |
| mypy 无报错 | ✅ | 27 sources, no issues |
| 17 个测试全部通过 | ✅ | 10 单元 + 7 集成（含 Mock） |

## 实测命令与输出

### ruff check

```
All checks passed!
```

### mypy

```
Success: no issues found in 27 source files
```

### pytest（17 测试全部通过）

```
tests/integration/test_agent_loop.py::TestBasicConversation::test_simple_text_response PASSED
tests/integration/test_agent_loop.py::TestBasicConversation::test_single_tool_call PASSED
tests/integration/test_agent_loop.py::TestBasicConversation::test_multi_turn_tool_calls PASSED
tests/integration/test_agent_loop.py::TestLoopSafety::test_max_iterations PASSED
tests/integration/test_agent_loop.py::TestLoopSafety::test_duplicate_detection PASSED
tests/integration/test_agent_loop.py::TestLoopSafety::test_unknown_tool PASSED
tests/integration/test_agent_loop.py::TestSessionState::test_session_messages_accumulate PASSED
tests/unit/test_time_utils.py::TestCalculateDepartureTime::test_basic_calculation PASSED
tests/unit/test_time_utils.py::TestCalculateDepartureTime::test_custom_buffer PASSED
tests/unit/test_time_utils.py::TestCalculateDepartureTime::test_no_buffer PASSED
tests/unit/test_time_utils.py::TestCalculateDepartureTime::test_with_timezone PASSED
tests/unit/test_time_utils.py::TestCalculateDepartureTime::test_invalid_time_format PASSED
tests/unit/test_time_utils.py::TestCalculateDepartureTime::test_overnight_trip PASSED
tests/unit/test_time_utils.py::TestCompareTravelTimes::test_basic_sorting PASSED
tests/unit/test_time_utils.py::TestCompareTravelTimes::test_empty_list PASSED
tests/unit/test_time_utils.py::TestCompareTravelTimes::test_single_route PASSED
tests/unit/test_time_utils.py::TestCompareTravelTimes::test_same_duration PASSED

============================= 17 passed in 0.40s ==============================
```

### mcp-agent chat（无 API Key 时的提示）

```
⚠ DEEPSEEK_API_KEY 未设置

请按以下步骤配置：
  1. 复制 .env.example 为 .env
  2. 编辑 .env，填入你的 DeepSeek API Key
     DEEPSEEK_API_KEY=sk-你的密钥
  3. 重新运行 mcp-agent chat
```

## 新增/修改的文件

| 文件 | 用途 | 测试覆盖 |
|------|------|----------|
| `src/mcp_agent/llm/models.py` | Message, ToolDefinition, ToolCall, LLMResponse | ✅ 通过 agent loop 测试间接覆盖 |
| `src/mcp_agent/llm/adapter.py` | LLMAdapter 抽象基类 | ✅ MockLLMAdapter 测试 |
| `src/mcp_agent/llm/deepseek.py` | DeepSeek API 适配器 | ⚠️ 需真实 API Key 验证 |
| `src/mcp_agent/tools/models.py` | LocalTool, ToolResult | ✅ |
| `src/mcp_agent/tools/registry.py` | ToolRegistry, ToolRouter | ✅ |
| `src/mcp_agent/tools/executor.py` | LocalToolExecutor | ✅ |
| `src/mcp_agent/tools/local/time_utils.py` | 出发时间计算、路线比较 | ✅ 10 个单元测试 |
| `src/mcp_agent/agent/session.py` | SessionState | ✅ |
| `src/mcp_agent/agent/loop.py` | AgentLoop（循环控制、安全机制） | ✅ 7 个集成测试 |
| `src/mcp_agent/agent/runtime.py` | AgentRuntime（组件组装） | ✅ |
| `src/mcp_agent/ui/prompts.py` | System Prompt 模板 | 间接覆盖 |
| `src/mcp_agent/ui/cli.py` | Rich CLI 交互界面 | 间接覆盖 |
| `src/mcp_agent/main.py` | chat 命令更新 | 间接覆盖 |
| `tests/unit/test_time_utils.py` | 时间工具单元测试 | — |
| `tests/integration/test_agent_loop.py` | Agent Loop 集成测试 | — |

## 遇到的问题与解决

1. **ruff UP035**（多个）：`Callable` 应改为 `collections.abc.Callable`。→ 自动修复
2. **ruff F541**（多个）：f-string 无占位符。→ 自动修复为普通字符串
3. **ruff E501**（3 处）：行太长。→ 手动断行和字符串拼接
4. **ruff B904**：except 块中 raise 未关联异常链。→ `raise ... from e`
5. **mypy assignment error**：`tools = None` 类型不兼容。→ 显式类型声明
6. **mypy union-attr**（deepseek.py）：OpenAI SDK 的 tool call 联合类型。→ `cast(ChatCompletionMessageFunctionToolCall, tc)`
7. **mypy attr-defined**：`ToolParameterProperty` 在 `llm.models` 而非 `tools.models`。→ 修正导入源
8. **mypy unused-ignore**：`hasattr` 守卫后 type: ignore 不再需要。→ 删除注释
9. **测试导入错误**：同上，测试文件也引错了模块。→ 修正导入

## 遗留事项

- **DeepSeek API Key 未配置**：`mcp-agent chat` 会引导用户配置 `.env`
- **真实 API 集成测试**：`test_deepseek_adapter.py` 需要在配置 Key 后编写
- **DeepSeek 模型名称未验证**：默认 `deepseek-chat`，需要确认 DeepSeek 最新模型名
- **Tool Calling 实际格式**：Mock 测试验证了架构正确性，但 DeepSeek 真实的 Tool Call JSON 格式需在配置 Key 后验证

## 架构确认

以下架构决策在 Phase 1 中已落地：

- **LLMAdapter 抽象**：业务代码不依赖具体 SDK，可替换为 OpenAI/Claude
- **ToolRouter 分离**：本地工具和 MCP 工具通过命名空间路由，Phase 3 接入 MCP 时无需改动核心逻辑
- **AgentLoop 安全机制**：最大循环次数、重复检测、未知工具处理、异常恢复均已实现
- **MockFirst 测试策略**：LLM 调用使用 Mock，不依赖外部 API 即可验证循环逻辑
