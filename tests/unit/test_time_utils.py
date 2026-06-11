"""测试本地时间工具函数 — 最晚出发时间计算和路线比较。"""

from __future__ import annotations

from mcp_agent.tools.local.time_utils import (
    calculate_departure_time,
    compare_travel_times,
)


class TestCalculateDepartureTime:
    """最晚出发时间计算测试。"""

    def test_basic_calculation(self) -> None:
        """基本计算：到达时间 - 行程耗时 - 缓冲 = 出发时间。"""
        result = calculate_departure_time(
            arrival_deadline="2026-06-11T09:00:00",
            travel_duration_minutes=45.0,
        )
        assert "2026-06-11 08:00" in result  # 9:00 - 45 - 15 = 8:00
        assert "45 分钟" in result
        assert "15 分钟" in result
        assert "60 分钟" in result  # total = 45 + 15

    def test_custom_buffer(self) -> None:
        """自定义缓冲时间。"""
        result = calculate_departure_time(
            arrival_deadline="2026-06-11T09:00:00",
            travel_duration_minutes=30.0,
            buffer_minutes=5.0,
        )
        assert "2026-06-11 08:25" in result  # 9:00 - 30 - 5 = 8:25
        assert "5 分钟" in result

    def test_no_buffer(self) -> None:
        """零缓冲时间。"""
        result = calculate_departure_time(
            arrival_deadline="2026-06-11T09:00:00",
            travel_duration_minutes=60.0,
            buffer_minutes=0.0,
        )
        assert "2026-06-11 08:00" in result

    def test_with_timezone(self) -> None:
        """带时区的时间格式。"""
        result = calculate_departure_time(
            arrival_deadline="2026-06-11T09:00:00+08:00",
            travel_duration_minutes=30.0,
            buffer_minutes=10.0,
        )
        assert "2026-06-11 08:20" in result

    def test_invalid_time_format(self) -> None:
        """无效时间格式应返回错误信息。"""
        result = calculate_departure_time(
            arrival_deadline="明天9点",
            travel_duration_minutes=30.0,
        )
        assert "错误" in result or "无法解析" in result

    def test_overnight_trip(self) -> None:
        """长时间行程（跨时段）。"""
        result = calculate_departure_time(
            arrival_deadline="2026-06-11T09:00:00",
            travel_duration_minutes=300.0,  # 5 小时
            buffer_minutes=30.0,
        )
        # 9:00 - 330min = 9:00 - 5h30m = 3:30
        assert "2026-06-11 03:30" in result


class TestCompareTravelTimes:
    """路线耗时比较测试。"""

    def test_basic_sorting(self) -> None:
        """基本排序：按耗时从快到慢。"""
        routes = [
            {"name": "公交", "duration_minutes": 52},
            {"name": "驾车", "duration_minutes": 35},
            {"name": "步行+地铁", "duration_minutes": 45},
        ]
        result = compare_travel_times(routes)
        lines = result.split("\n")
        # 驾车(35) 应该排第一
        assert "驾车" in lines[1]
        assert "35" in lines[1]
        # 步行+地铁(45) 第二
        assert "步行+地铁" in lines[2]
        # 公交(52) 第三
        assert "公交" in lines[3]

    def test_empty_list(self) -> None:
        """空路线列表。"""
        result = compare_travel_times([])
        assert "没有" in result

    def test_single_route(self) -> None:
        """单条路线。"""
        routes = [{"name": "驾车", "duration_minutes": 30}]
        result = compare_travel_times(routes)
        assert "驾车" in result
        assert "30" in result

    def test_same_duration(self) -> None:
        """相同耗时的路线。"""
        routes = [
            {"name": "路线A", "duration_minutes": 40},
            {"name": "路线B", "duration_minutes": 40},
        ]
        result = compare_travel_times(routes)
        lines = result.split("\n")
        assert len(lines) == 3  # header + 2 routes
