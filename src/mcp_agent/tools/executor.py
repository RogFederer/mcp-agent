"""本地工具执行器 — 执行本地 Python 函数工具调用。"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from .models import ToolResult

logger = logging.getLogger(__name__)


class LocalToolExecutor:
    """本地工具执行器，负责执行 ToolRegistry 中注册的 Python 函数。

    提供超时保护、异常捕获和结果标准化。
    """

    def __init__(self, tool_timeout: float = 30.0) -> None:
        """初始化执行器。

        Args:
            tool_timeout: 单次工具调用的超时时间（秒）
        """
        self._timeout = tool_timeout

    async def execute(
        self,
        tool_name: str,
        params: dict[str, Any],
        executor_func: Callable[..., Any],
    ) -> ToolResult:
        """异步执行工具调用。

        自动检测 executor_func 是同步函数还是异步函数：
        - 同步函数（本地工具）→ 线程池执行，避免阻塞事件循环
        - 异步函数（MCP 工具）→ 直接 await，共享事件循环

        Args:
            tool_name: 工具名称（仅用于日志）
            params: 工具参数字典
            executor_func: 实际执行函数（同步或异步）

        Returns:
            ToolResult：包含执行结果或错误信息
        """
        logger.debug("执行工具: %s, params=%s", tool_name, params)

        try:
            if asyncio.iscoroutinefunction(executor_func):
                # 异步工具（MCP）：直接 await
                coro = executor_func(**params)
                result = await asyncio.wait_for(coro, timeout=self._timeout)
            else:
                # 同步工具（本地）：线程池执行
                loop = asyncio.get_running_loop()
                result = await asyncio.wait_for(
                    loop.run_in_executor(None, lambda: executor_func(**params)),
                    timeout=self._timeout,
                )

            # 标准化返回值
            if isinstance(result, ToolResult):
                return result
            return ToolResult.ok(content=str(result))

        except TimeoutError:
            logger.warning("工具执行超时: %s (%.1fs)", tool_name, self._timeout)
            return ToolResult.fail(f"工具 {tool_name} 执行超时（>{self._timeout}秒）")

        except Exception as e:
            logger.exception("工具执行异常: %s", tool_name)
            return ToolResult.fail(f"工具 {tool_name} 执行失败: {e}")
