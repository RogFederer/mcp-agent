"""权限策略数据模型。"""

from __future__ import annotations

from enum import StrEnum


class RiskLevel(StrEnum):
    """操作风险等级。"""

    READ_ONLY = "read_only"
    LOCAL_WRITE = "local_write"
    EXTERNAL_WRITE = "external_write"
    PAYMENT = "payment"


class ApprovalResult(StrEnum):
    """审批结果。"""

    ALLOW = "allow"
    DENY = "deny"
    ASK_USER = "ask_user"
