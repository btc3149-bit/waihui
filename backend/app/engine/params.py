"""计酬参数：平台默认模板（封版）+ 租户覆盖校验。"""
from copy import deepcopy
from decimal import Decimal, InvalidOperation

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


def _decimal(value, field: str) -> Decimal:
    if isinstance(value, bool) or value is None or isinstance(value, (dict, list, tuple)):
        raise ValueError(f"{field} 必须为数字")
    try:
        d = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field} 必须为数字") from None
    if not d.is_finite():
        raise ValueError(f"{field} 必须为有限数字")
    return d


def _small_int(value, field: str, minimum: int = 0, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field} 必须为整数")
    if value < minimum or (maximum is not None and value > maximum):
        bound = f"{minimum}~{maximum}" if maximum is not None else f">={minimum}"
        raise ValueError(f"{field} 超出范围（{bound}）")
    return value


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
            rate = _decimal(v, f"grade_rates.{k}")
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
            gate = _small_int(v, f"grade_gates.{k}")
            if gate < int(base["grade_gates"][str(k)]):
                raise ValueError(f"L{k} 门控不得低于平台模板 {base['grade_gates'][str(k)]}")

    if "payout_cap" in override:
        cap = _decimal(override["payout_cap"], "payout_cap")
        if cap > Decimal(str(base["payout_cap"])) or cap <= 0:
            raise ValueError("payout_cap 不得高于平台封顶")

    for flag in ("matching_enabled", "active_gate_enabled", "dynamic_compression", "tier_enabled"):
        if flag in override and not isinstance(override[flag], bool):
            raise ValueError(f"{flag} 必须为布尔值")

    if "matching_rate" in override:
        rate = _decimal(override["matching_rate"], "matching_rate")
        cap = _decimal(base["matching_rate"], "平台 matching_rate")
        if rate < 0 or rate > cap:
            raise ValueError(f"matching_rate 必须在 0 ~ {cap} 之间")

    if "tier_rules" in override:
        rules = override["tier_rules"]
        if not isinstance(rules, dict):
            raise ValueError("tier_rules 必须为对象")
        known_tiers = set(base.get("tier_rules", {}))
        allowed = {"threshold", "extra_generations", "rate_bonus", "leadership_pool_share"}
        for name, rule in rules.items():
            if name not in known_tiers:
                raise ValueError(f"未知 tier：{name}")
            if not isinstance(rule, dict):
                raise ValueError(f"tier_rules.{name} 必须为对象")
            extra_keys = set(rule) - allowed
            if extra_keys:
                raise ValueError(f"tier_rules.{name} 含不允许的字段：{sorted(extra_keys)}")
            missing = {"threshold", "extra_generations", "rate_bonus"} - set(rule)
            if missing:
                raise ValueError(f"tier_rules.{name} 缺少字段：{sorted(missing)}")
            threshold = _decimal(rule["threshold"], f"tier_rules.{name}.threshold")
            if threshold <= 0:
                raise ValueError(f"tier_rules.{name}.threshold 必须大于 0")
            _small_int(
                rule["extra_generations"], f"tier_rules.{name}.extra_generations", minimum=0, maximum=10
            )
            bonus = _decimal(rule["rate_bonus"], f"tier_rules.{name}.rate_bonus")
            if bonus < 0 or bonus > Decimal("0.10"):
                raise ValueError(f"tier_rules.{name}.rate_bonus 必须在 0 ~ 0.10 之间")
            if "leadership_pool_share" in rule:
                share = _decimal(rule["leadership_pool_share"], f"tier_rules.{name}.leadership_pool_share")
                if share < 0 or share >= 1:
                    raise ValueError(f"tier_rules.{name}.leadership_pool_share 必须在 [0, 1) 之间")

    if "tier_extra_rates" in override:
        rates = override["tier_extra_rates"]
        if not isinstance(rates, dict):
            raise ValueError("tier_extra_rates 必须为对象")
        known = set(base.get("tier_extra_rates", {}))
        for k, v in rates.items():
            if str(k) not in known:
                raise ValueError(f"未知额外代数：{k}")
            rate = _decimal(v, f"tier_extra_rates.{k}")
            if rate < 0 or rate > 1:
                raise ValueError(f"L{k} 额外费率超出范围")

    if "tier_extra_gates" in override:
        gates = override["tier_extra_gates"]
        if not isinstance(gates, dict):
            raise ValueError("tier_extra_gates 必须为对象")
        known = set(base.get("tier_extra_gates", {}))
        for k, v in gates.items():
            if str(k) not in known:
                raise ValueError(f"未知额外代数：{k}")
            gate = _small_int(v, f"tier_extra_gates.{k}", minimum=0, maximum=100)
            base_gate = int(base["tier_extra_gates"][str(k)])
            if gate < base_gate:
                raise ValueError(f"L{k} 额外门控不得低于平台模板 {base_gate}")


def validate_platform_template(config: dict) -> None:
    """校验平台默认参数模板结构（写入前拦截脏模板，避免后续租户校验/计算时 500）。"""
    if not isinstance(config, dict):
        raise ValueError("配置必须为对象")
    unknown = set(config) - set(DEFAULT_CONFIG)
    if unknown:
        raise ValueError(f"未知字段：{sorted(unknown)}")

    if "grade_rates" in config:
        rates = config["grade_rates"]
        if not isinstance(rates, dict):
            raise ValueError("grade_rates 必须为对象")
        for k, v in rates.items():
            if str(k) not in DEFAULT_CONFIG["grade_rates"]:
                raise ValueError(f"未知代数：{k}")
            rate = _decimal(v, f"grade_rates.{k}")
            if rate < 0 or rate > 1:
                raise ValueError(f"L{k} 费率超出范围")
        if sum(Decimal(str(v)) for v in rates.values()) > Decimal("0.90"):
            raise ValueError("级差费率合计不得超过 90%")

    if "grade_gates" in config:
        gates = config["grade_gates"]
        if not isinstance(gates, dict):
            raise ValueError("grade_gates 必须为对象")
        for k, v in gates.items():
            if str(k) not in DEFAULT_CONFIG["grade_gates"]:
                raise ValueError(f"未知代数：{k}")
            _small_int(v, f"grade_gates.{k}")

    if "matching_rate" in config:
        rate = _decimal(config["matching_rate"], "matching_rate")
        if rate < 0 or rate > 1:
            raise ValueError("matching_rate 必须在 0 ~ 1 之间")
    if "payout_cap" in config:
        cap = _decimal(config["payout_cap"], "payout_cap")
        if cap <= 0 or cap > 1:
            raise ValueError("payout_cap 必须在 (0, 1] 之间")

    for flag in ("matching_enabled", "active_gate_enabled", "dynamic_compression", "tier_enabled"):
        if flag in config and not isinstance(config[flag], bool):
            raise ValueError(f"{flag} 必须为布尔值")

    if "min_rates" in config:
        mr = config["min_rates"]
        if not isinstance(mr, dict):
            raise ValueError("min_rates 必须为对象")
        for k, v in mr.items():
            if str(k) not in DEFAULT_CONFIG["grade_rates"]:
                raise ValueError(f"min_rates 未知代数：{k}")
            d = _decimal(v, f"min_rates.{k}")
            if d < 0 or d > 1:
                raise ValueError(f"min_rates.{k} 超出范围")

    if "tier_rules" in config:
        rules = config["tier_rules"]
        if not isinstance(rules, dict):
            raise ValueError("tier_rules 必须为对象")
        allowed = {"threshold", "extra_generations", "rate_bonus", "leadership_pool_share"}
        for name, rule in rules.items():
            if name not in DEFAULT_CONFIG["tier_rules"]:
                raise ValueError(f"未知 tier：{name}")
            if not isinstance(rule, dict):
                raise ValueError(f"tier_rules.{name} 必须为对象")
            extra = set(rule) - allowed
            if extra:
                raise ValueError(f"tier_rules.{name} 含不允许的字段：{sorted(extra)}")
            missing = {"threshold", "extra_generations", "rate_bonus"} - set(rule)
            if missing:
                raise ValueError(f"tier_rules.{name} 缺少字段：{sorted(missing)}")
            threshold = _decimal(rule["threshold"], f"tier_rules.{name}.threshold")
            if threshold <= 0:
                raise ValueError(f"tier_rules.{name}.threshold 必须大于 0")
            _small_int(rule["extra_generations"], f"tier_rules.{name}.extra_generations", minimum=0, maximum=10)
            bonus = _decimal(rule["rate_bonus"], f"tier_rules.{name}.rate_bonus")
            if bonus < 0 or bonus > Decimal("0.10"):
                raise ValueError(f"tier_rules.{name}.rate_bonus 必须在 0 ~ 0.10 之间")
            if "leadership_pool_share" in rule:
                share = _decimal(rule["leadership_pool_share"], f"tier_rules.{name}.leadership_pool_share")
                if share < 0 or share >= 1:
                    raise ValueError(f"tier_rules.{name}.leadership_pool_share 必须在 [0, 1) 之间")

    if "tier_extra_rates" in config:
        rates = config["tier_extra_rates"]
        if not isinstance(rates, dict):
            raise ValueError("tier_extra_rates 必须为对象")
        for k, v in rates.items():
            if str(k) not in DEFAULT_CONFIG["tier_extra_rates"]:
                raise ValueError(f"未知额外代数：{k}")
            rate = _decimal(v, f"tier_extra_rates.{k}")
            if rate < 0 or rate > 1:
                raise ValueError(f"L{k} 额外费率超出范围")

    if "tier_extra_gates" in config:
        gates = config["tier_extra_gates"]
        if not isinstance(gates, dict):
            raise ValueError("tier_extra_gates 必须为对象")
        for k, v in gates.items():
            if str(k) not in DEFAULT_CONFIG["tier_extra_gates"]:
                raise ValueError(f"未知额外代数：{k}")
            _small_int(v, f"tier_extra_gates.{k}", minimum=0, maximum=100)
