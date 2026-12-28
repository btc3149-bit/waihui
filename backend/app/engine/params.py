"""计酬参数：平台默认模板（封版）+ 租户覆盖校验。"""
from copy import deepcopy
from decimal import Decimal

# 方案文档 v2 §3.1 / §3.2 / §3.3 封版默认模板
DEFAULT_CONFIG: dict = {
    "grade_rates": {
        "1": "0.18", "2": "0.15", "3": "0.12", "4": "0.10", "5": "0.09",
        "6": "0.08", "7": "0.06", "8": "0.05", "9": "0.04", "10": "0.03",
    },
    "grade_gates": {
        "1": 1, "2": 1, "3": 2, "4": 2, "5": 3,
        "6": 3, "7": 4, "8": 4, "9": 5, "10": 5,
    },
    "matching_rate": "0.10",
    "matching_enabled": True,
    "payout_cap": "0.99",
    "active_gate_enabled": True,
    "dynamic_compression": False,  # 二期启用
    "min_rates": {"1": "0.15"},  # 平台对租户覆盖的下限约束（防恶性挖人）
    # 晋级机制（三期模块 13）：按团队累计业绩自动晋级，解锁更高代差或加成
    "tier_enabled": False,  # 开关（默认关闭，租户可开启）
    "tier_rules": {
        "Silver": {
            "threshold": "50000",  # 团队累计业绩费达 50,000 USDT
            "extra_generations": 2,  # 解锁额外 2 代（L11/L12）
            "rate_bonus": "0.00",  # 费率加成（0 = 不加成，只解锁代数）
        },
        "Gold": {
            "threshold": "200000",  # 团队累计业绩费达 200,000 USDT
            "extra_generations": 5,  # 解锁额外 5 代（L11~L15）
            "rate_bonus": "0.00",
            "leadership_pool_share": "0.05",  # Gold 节点额外参与领导奖池（池子的 5%）
        },
    },
    "tier_extra_rates": {  # 解锁代数的费率（Silver/Gold 通用）
        "11": "0.02", "12": "0.02", "13": "0.01", "14": "0.01", "15": "0.01",
    },
    "tier_extra_gates": {  # 解锁代数的门控
        "11": 5, "12": 5, "13": 6, "14": 6, "15": 6,
    },
}

TENANT_OVERRIDABLE_KEYS = {
    "grade_rates", "grade_gates", "matching_rate", "matching_enabled",
    "payout_cap", "active_gate_enabled", "dynamic_compression",
    "tier_enabled", "tier_rules", "tier_extra_rates", "tier_extra_gates",
}


def platform_default_config() -> dict:
    return deepcopy(DEFAULT_CONFIG)


def _deep_merge(base: dict, patch: dict) -> dict:
    for key, value in patch.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            base[key] = {**base[key], **deepcopy(value)}
        else:
            base[key] = deepcopy(value)
    return base


def effective_config(template: dict | None, override: dict | None) -> dict:
    cfg = deepcopy(DEFAULT_CONFIG)
    if template:
        cfg = _deep_merge(cfg, template)
    if override:
        cfg = _deep_merge(cfg, override)
    return cfg


def validate_tenant_override(override: dict, template: dict | None) -> None:
    """租户覆盖必须在平台约束内，否则抛 ValueError。"""
    base = effective_config(template, None)
    if not isinstance(override, dict):
        raise ValueError("配置必须为对象")
    unknown = set(override) - TENANT_OVERRIDABLE_KEYS
    if unknown:
        raise ValueError(f"不允许租户覆盖的字段：{sorted(unknown)}")

    if "grade_rates" in override:
        rates = override["grade_rates"]
        if not isinstance(rates, dict):
            raise ValueError("grade_rates 必须为对象")
        for k, v in rates.items():
            if str(k) not in base["grade_rates"]:
                raise ValueError(f"未知代数：{k}")
            rate = Decimal(str(v))
            if rate < 0 or rate > 1:
                raise ValueError(f"L{k} 费率超出范围")
        total = sum(Decimal(str(v)) for v in {**base["grade_rates"], **rates}.values())
        if total > Decimal("0.90"):
            raise ValueError("级差费率合计不得超过 90%")
        floor = Decimal(str(base.get("min_rates", {}).get("1", "0")))
        if Decimal(str(rates.get("1", base["grade_rates"]["1"]))) < floor:
            raise ValueError(f"L1 费率不得低于平台下限 {floor}")

    if "grade_gates" in override:
        gates = override["grade_gates"]
        if not isinstance(gates, dict):
            raise ValueError("grade_gates 必须为对象")
        for k, v in gates.items():
            if str(k) not in base["grade_gates"]:
                raise ValueError(f"未知代数：{k}")
            if int(v) < int(base["grade_gates"][str(k)]):
                raise ValueError(f"L{k} 门控不得低于平台模板 {base['grade_gates'][str(k)]}")

    if "payout_cap" in override:
        cap = Decimal(str(override["payout_cap"]))
        if cap > Decimal(str(base["payout_cap"])) or cap <= 0:
            raise ValueError("payout_cap 不得高于平台封顶")
