"""权限审批策略 — 根据工具风险等级决定是否允许执行。"""

from __future__ import annotations

import logging

from .models import ApprovalResult, RiskLevel

logger = logging.getLogger(__name__)

# 工具名 → 风险等级映射
_TOOL_RISK_MAP: dict[str, RiskLevel] = {
    # 本地工具（只读/本地写）
    "local_calculate_departure_time": RiskLevel.READ_ONLY,
    "local_compare_travel_times": RiskLevel.READ_ONLY,
    "local_save_preference": RiskLevel.LOCAL_WRITE,
    # MCP 工具（只读查询）
    "amap_maps_geo": RiskLevel.READ_ONLY,
    "amap_maps_regeocode": RiskLevel.READ_ONLY,
    "amap_maps_direction_driving": RiskLevel.READ_ONLY,
    "amap_maps_direction_walking": RiskLevel.READ_ONLY,
    "amap_maps_direction_bicycling": RiskLevel.READ_ONLY,
    "amap_maps_direction_transit_integrated": RiskLevel.READ_ONLY,
    "amap_maps_distance": RiskLevel.READ_ONLY,
    "amap_maps_text_search": RiskLevel.READ_ONLY,
    "amap_maps_around_search": RiskLevel.READ_ONLY,
    "amap_maps_search_detail": RiskLevel.READ_ONLY,
    "amap_maps_weather": RiskLevel.READ_ONLY,
    "amap_maps_ip_location": RiskLevel.READ_ONLY,
    # APP 联动工具（外部写）
    "amap_maps_schema_navi": RiskLevel.EXTERNAL_WRITE,
    "amap_maps_schema_take_taxi": RiskLevel.EXTERNAL_WRITE,
    "amap_maps_schema_personal_map": RiskLevel.EXTERNAL_WRITE,
}


class ApprovalPolicy:
    """工具执行审批策略。

    风险等级：
    - READ_ONLY: 自动放行（默认）
    - LOCAL_WRITE: 根据配置决定（默认放行，可改为需要确认）
    - EXTERNAL_WRITE: 需要用户确认
    - PAYMENT: 代码级拒绝，不可绕过
    """

    def __init__(self, local_write_requires_approval: bool = False) -> None:
        self._local_write_requires_approval = local_write_requires_approval

    def check(self, tool_name: str) -> ApprovalResult:
        """检查工具调用是否需要审批。

        Args:
            tool_name: 工具名称（含命名空间前缀）

        Returns:
            审批结果
        """
        risk = _TOOL_RISK_MAP.get(tool_name, RiskLevel.READ_ONLY)

        if risk == RiskLevel.PAYMENT:
            logger.warning("拒绝 PAYMENT 操作: %s", tool_name)
            return ApprovalResult.DENY

        if risk == RiskLevel.EXTERNAL_WRITE:
            logger.info("EXTERNAL_WRITE 操作需用户确认: %s", tool_name)
            return ApprovalResult.ASK_USER

        if risk == RiskLevel.LOCAL_WRITE and self._local_write_requires_approval:
            return ApprovalResult.ASK_USER

        # READ_ONLY 和 LOCAL_WRITE（默认放行）
        return ApprovalResult.ALLOW

    def is_payment(self, tool_name: str) -> bool:
        """检查是否为支付操作（用于代码级拦截）。"""
        return _TOOL_RISK_MAP.get(tool_name) == RiskLevel.PAYMENT
