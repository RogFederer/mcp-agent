"""本地工具 — 出行时间计算。

提供与出行时间相关的确定性计算，包括最晚出发时间、时间差比较等。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any


def calculate_departure_time(
    arrival_deadline: str,
    travel_duration_minutes: float,
    buffer_minutes: float = 15.0,
) -> str:
    """计算最晚出发时间。

    根据最晚到达时间和行程耗时，反推建议的最晚出发时间。
    默认预留 15 分钟缓冲，用于应对意外延误。

    Args:
        arrival_deadline: 最晚到达时间，ISO 8601 格式字符串（如 "2026-06-11T09:00:00+08:00"）
        travel_duration_minutes: 行程预计耗时（分钟）
        buffer_minutes: 缓冲时间（分钟），默认 15

    Returns:
        可读的最晚出发时间描述，包含具体时间和缓冲说明
    """
    # 解析截止时间
    try:
        deadline = datetime.fromisoformat(arrival_deadline)
    except ValueError:
        # 尝试无时区格式，假设为本地时间
        try:
            deadline = datetime.strptime(arrival_deadline, "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            return f"错误：无法解析时间 '{arrival_deadline}'，请使用 ISO 8601 格式"

    # 计算最晚出发时间 = 截止时间 - 行程时间 - 缓冲时间
    total_minutes = travel_duration_minutes + buffer_minutes
    departure_time = deadline - timedelta(minutes=total_minutes)

    return (
        f"最晚出发时间：{departure_time.strftime('%Y-%m-%d %H:%M')}\n"
        f"行程耗时 {travel_duration_minutes:.0f} 分钟，"
        f"缓冲 {buffer_minutes:.0f} 分钟，"
        f"总共需要 {total_minutes:.0f} 分钟"
    )


def compare_travel_times(
    routes: list[dict[str, Any]],
) -> str:
    """比较不同路线的耗时并排序。

    Args:
        routes: 路线列表，每项需包含 name（路线名称）和 duration_minutes（耗时分钟数）

    Returns:
        排序后的路线耗时比较结果
    """
    if not routes:
        return "没有可比较的路线"

    sorted_routes = sorted(routes, key=lambda r: r.get("duration_minutes", 0))
    lines = ["路线耗时比较（从快到慢）："]
    for i, route in enumerate(sorted_routes, 1):
        name = route.get("name", f"路线{i}")
        duration = route.get("duration_minutes", 0)
        lines.append(f"  {i}. {name}: {duration:.0f} 分钟")
    return "\n".join(lines)
