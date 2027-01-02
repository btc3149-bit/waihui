"""请求/响应模型。金额字段一律 Decimal（pydantic 从字符串解析，避免 float 误差）。"""
import re
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PERIOD_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def check_period(v: str) -> str:
    if not PERIOD_RE.match(v or ""):
        raise ValueError("周期格式必须为 YYYY-MM")
    return v


class LoginIn(BaseModel):
    # 登录入参也要限长：超长用户名会进入防爆破计数表的 key，且避免超大口令白跑 PBKDF2
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordIn(BaseModel):
    old_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class ResetPasswordIn(BaseModel):
    new_password: str = Field(min_length=1, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    tenant_id: int | None
    user_id: int
    display_name: str


class TenantCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    code: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    leader_username: str = Field(min_length=2, max_length=64)
    leader_password: str = Field(min_length=6, max_length=128)
    leader_display_name: str | None = None
    platform_route: Literal["cascade", "escrow"] = "escrow"


class TenantPatch(BaseModel):
    status: Literal["active", "disabled"] | None = None
    platform_route: Literal["cascade", "escrow"] | None = None
    billing_plan: Literal["free", "pro", "enterprise"] | None = None
    max_members: int | None = Field(default=None, ge=0)
    max_nodes: int | None = Field(default=None, ge=1)


class RuleConfigIn(BaseModel):
    config: dict


class MemberCreate(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    display_name: str | None = None
    parent_node_id: int | None = None


class AccountCreate(BaseModel):
    member_node_id: int
    broker: str = Field(min_length=1, max_length=64)
    account_no: str = Field(min_length=1, max_length=64)
    master_account: str = Field(default="", max_length=64)


class SettlementItemIn(BaseModel):
    investor_account: str = Field(min_length=1, max_length=64)
    member_username: str | None = Field(default=None, max_length=64)  # 为空时按已挂载账户解析归属
    net_profit: Decimal
    performance_fee: Decimal
    hwm_flag: bool = False


class AdjustmentIn(BaseModel):
    member_username: str
    type: Literal["withdrawal_reversal", "settlement_correction", "correction"] = "correction"
    amount: Decimal
    related_period: str | None = None
    note: str | None = None

    @field_validator("related_period")
    @classmethod
    def _v_period(cls, v):
        return check_period(v) if v else v


class ConnectorItemIn(BaseModel):
    """connector 推送的明细：只带 investor 账户号，归属由系统按已挂载账户解析。"""

    investor_account: str = Field(min_length=1, max_length=64)
    net_profit: Decimal
    performance_fee: Decimal
    hwm_flag: bool = True


class ConnectorPushIn(BaseModel):
    period: str
    broker: str = Field(min_length=1, max_length=64)
    master_account: str = Field(default="", max_length=64)
    external_ref: str | None = Field(default=None, max_length=128)
    items: list[ConnectorItemIn] = Field(default_factory=list, max_length=5000)
    adjustments: list[AdjustmentIn] = Field(default_factory=list, max_length=5000)

    @field_validator("period")
    @classmethod
    def _v_period(cls, v):
        return check_period(v)


class SettlementImportIn(BaseModel):
    period: str
    broker: str = Field(min_length=1, max_length=64)
    master_account: str = Field(default="", max_length=64)
    source: Literal["manual", "csv", "mt5", "pamm_api"] = "manual"
    items: list[SettlementItemIn] = Field(default_factory=list, max_length=5000)
    adjustments: list[AdjustmentIn] = Field(default_factory=list, max_length=5000)

    @field_validator("period")
    @classmethod
    def _v_period(cls, v):
        return check_period(v)


class CsvImportIn(BaseModel):
    period: str
    broker: str = Field(min_length=1, max_length=64)
    master_account: str = Field(default="", max_length=64)
    # 2M 字符上限（约 2~6 MB）作为请求体上限之外的第二道防线
    csv: str = Field(max_length=2_000_000)

    @field_validator("period")
    @classmethod
    def _v_period(cls, v):
        return check_period(v)


class ComputeIn(BaseModel):
    period: str

    @field_validator("period")
    @classmethod
    def _v_period(cls, v):
        return check_period(v)


class PayoutAddressIn(BaseModel):
    address: str = Field(min_length=10, max_length=128)
    chain: Literal["TRC20", "ERC20", "BEP20"] = "TRC20"


class BatchCreateIn(BaseModel):
    period: str
    broker: str | None = Field(default=None, max_length=64)
    channel: Literal["manual", "exchange", "hot_wallet"] = "manual"

    @field_validator("period")
    @classmethod
    def _v_period(cls, v):
        return check_period(v)


class ExchangeConfigIn(BaseModel):
    exchange: Literal["binance"] = "binance"
    api_key: str = Field(min_length=8, max_length=256)
    api_secret: str = Field(min_length=8, max_length=256)
    network: Literal["TRC20", "ERC20", "BEP20"] = "TRC20"
    enabled: bool = True


class PayoutReportIn(BaseModel):
    item_id: int
    tx_hash: str = Field(min_length=10, max_length=128)


class ExecuteIn(BaseModel):
    tx_ref: str | None = Field(default=None, max_length=128)


class PlatformSettlementIn(BaseModel):
    period: str

    @field_validator("period")
    @classmethod
    def _v_period(cls, v):
        return check_period(v)


class PlatformSettlementPatch(BaseModel):
    status: Literal["pending", "reconciled", "paid"]


class CascadeReconcileIn(BaseModel):
    """cascade 路线对账：填券商侧上报的平台分成（可选：团队长池子）。"""

    reported_platform_share: Decimal
    reported_tenant_pool: Decimal | None = None
    note: str | None = None


class RiskResolveIn(BaseModel):
    """风控旗标处置：dismiss 解除嫌疑；forfeit 没收该节点指定周期的未打款佣金（归平台）。"""

    action: Literal["dismiss", "forfeit"]
    period: str | None = None
    note: str | None = None

    @field_validator("period")
    @classmethod
    def _v_period(cls, v):
        return check_period(v) if v else v


# ============ 平台接入目录（券商 / 交易所） ============
BROKER_ACCESS_MODES = ("mt5", "pamm_api", "csv", "manual")
EXCHANGE_PAYOUT_CHAINS = ("TRC20", "ERC20", "BEP20")


def _check_url(v: str) -> str:
    if v and not (v.startswith("http://") or v.startswith("https://")):
        raise ValueError("链接必须以 http:// 或 https:// 开头")
    return v


class ImportVerifyIn(BaseModel):
    """历史业绩导入核验（P2）：verified 通过 / rejected 驳回（必填理由）。"""

    decision: Literal["verified", "rejected"]
    reject_reason: str = Field(default="", max_length=500)


class BrokerIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    code: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    logo_url: str = Field(default="", max_length=500)
    website: str = Field(default="", max_length=300)
    access_modes: list[str] = Field(default_factory=list, max_length=8)
    is_partner: bool = False
    status: Literal["enabled", "disabled"] = "enabled"
    description: str = Field(default="", max_length=2000)
    sort_order: int = Field(default=0, ge=-100000, le=100000)

    @field_validator("code", mode="before")
    @classmethod
    def _v_code(cls, v):
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("logo_url", "website")
    @classmethod
    def _v_url(cls, v: str) -> str:
        return _check_url(v.strip())

    @field_validator("access_modes")
    @classmethod
    def _v_modes(cls, v: list[str]) -> list[str]:
        for m in v:
            if m not in BROKER_ACCESS_MODES:
                raise ValueError(f"对接方式只能是：{' / '.join(BROKER_ACCESS_MODES)}")
        return list(dict.fromkeys(v))


class BrokerPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    code: str | None = Field(default=None, min_length=2, max_length=40, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    logo_url: str | None = Field(default=None, max_length=500)
    website: str | None = Field(default=None, max_length=300)
    access_modes: list[str] | None = Field(default=None, max_length=8)
    is_partner: bool | None = None
    status: Literal["enabled", "disabled"] | None = None
    description: str | None = Field(default=None, max_length=2000)
    sort_order: int | None = Field(default=None, ge=-100000, le=100000)

    @field_validator("code", mode="before")
    @classmethod
    def _v_code(cls, v):
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("logo_url", "website")
    @classmethod
    def _v_url(cls, v):
        return _check_url(v.strip()) if isinstance(v, str) else v

    @field_validator("access_modes")
    @classmethod
    def _v_modes(cls, v):
        if v is None:
            return v
        for m in v:
            if m not in BROKER_ACCESS_MODES:
                raise ValueError(f"对接方式只能是：{' / '.join(BROKER_ACCESS_MODES)}")
        return list(dict.fromkeys(v))


class ExchangeIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    code: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    logo_url: str = Field(default="", max_length=500)
    website: str = Field(default="", max_length=300)
    payout_chains: list[str] = Field(default_factory=list, max_length=8)
    status: Literal["enabled", "disabled"] = "enabled"
    description: str = Field(default="", max_length=2000)
    sort_order: int = Field(default=0, ge=-100000, le=100000)

    @field_validator("code", mode="before")
    @classmethod
    def _v_code(cls, v):
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("logo_url", "website")
    @classmethod
    def _v_url(cls, v: str) -> str:
        return _check_url(v.strip())

    @field_validator("payout_chains")
    @classmethod
    def _v_chains(cls, v: list[str]) -> list[str]:
        for c in v:
            if c not in EXCHANGE_PAYOUT_CHAINS:
                raise ValueError(f"打款链只能是：{' / '.join(EXCHANGE_PAYOUT_CHAINS)}")
        return list(dict.fromkeys(v))


class ExchangePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    code: str | None = Field(default=None, min_length=2, max_length=40, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    logo_url: str | None = Field(default=None, max_length=500)
    website: str | None = Field(default=None, max_length=300)
    payout_chains: list[str] | None = Field(default=None, max_length=8)
    status: Literal["enabled", "disabled"] | None = None
    description: str | None = Field(default=None, max_length=2000)
    sort_order: int | None = Field(default=None, ge=-100000, le=100000)

    @field_validator("code", mode="before")
    @classmethod
    def _v_code(cls, v):
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("logo_url", "website")
    @classmethod
    def _v_url(cls, v):
        return _check_url(v.strip()) if isinstance(v, str) else v

    @field_validator("payout_chains")
    @classmethod
    def _v_chains(cls, v):
        if v is None:
            return v
        for c in v:
            if c not in EXCHANGE_PAYOUT_CHAINS:
                raise ValueError(f"打款链只能是：{' / '.join(EXCHANGE_PAYOUT_CHAINS)}")
        return list(dict.fromkeys(v))


# ============ 信号源（步骤 2） ============
SIGNAL_STATUSES = ("draft", "raising", "running", "paused", "offline")
SIGNAL_RISK_LEVELS = ("low", "medium", "high")
SIGNAL_PROVIDERS = ("platform", "third_party", "other")


def _clean_str_list(v: list[str], *, max_items: int, max_len: int = 24) -> list[str]:
    out: list[str] = []
    for x in v:
        s = (x or "").strip()
        if not s:
            continue
        if len(s) > max_len:
            raise ValueError(f"单项长度不能超过 {max_len} 个字符")
        if s not in out:
            out.append(s)
    if len(out) > max_items:
        raise ValueError(f"最多 {max_items} 项")
    return out


class _SignalFields(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    code: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    status: Literal["draft", "raising", "running", "paused", "offline"] = "draft"
    broker_id: int | None = None
    master_account: str = Field(default="", max_length=64)
    pamm_url: str = Field(default="", max_length=500)
    logo_url: str = Field(default="", max_length=500)
    provider: Literal["platform", "third_party", "other"] = "platform"
    provider_name: str = Field(default="", max_length=80)
    strategy_type: str = Field(default="", max_length=40)
    symbols: list[str] = Field(default_factory=list, max_length=20)
    risk_level: Literal["low", "medium", "high"] = "medium"
    start_date: str = Field(default="", max_length=10)
    min_follow_amount: Decimal = Field(default=Decimal("0"), ge=0, le=Decimal("1000000000"))
    fee_note: str = Field(default="", max_length=300)
    summary: str = Field(default="", max_length=300)
    description: str = Field(default="", max_length=4000)
    notice: str = Field(default="", max_length=4000)
    tags: list[str] = Field(default_factory=list, max_length=10)
    sort_order: int = Field(default=0, ge=-100000, le=100000)
    base_capital: Decimal = Field(default=Decimal("10000"), ge=1, le=Decimal("1000000000000"))
    platform_share_pct: Decimal = Field(default=Decimal("0"), ge=0, le=100)  # 信号源从平台 20% 服务费中分成的比例（%）
    # 业绩（人工录入兜底；步骤 3 接入自动计算）
    stat_return_total: Decimal | None = Field(default=None, ge=-100, le=100000)
    stat_return_1m: Decimal | None = Field(default=None, ge=-100, le=100000)
    stat_return_3m: Decimal | None = Field(default=None, ge=-100, le=100000)
    stat_return_6m: Decimal | None = Field(default=None, ge=-100, le=100000)
    stat_return_12m: Decimal | None = Field(default=None, ge=-100, le=100000)
    stat_max_drawdown: Decimal | None = Field(default=None, ge=0, le=100)
    stat_win_rate: Decimal | None = Field(default=None, ge=0, le=100)
    stat_running_days: int | None = Field(default=None, ge=0, le=100000)
    stat_followers: int | None = Field(default=None, ge=0, le=100000000)
    stat_aum: Decimal | None = Field(default=None, ge=0, le=Decimal("1000000000000"))

    @field_validator("code", mode="before")
    @classmethod
    def _v_sig_code(cls, v):
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("pamm_url", "logo_url")
    @classmethod
    def _v_sig_url(cls, v: str) -> str:
        return _check_url(v.strip())

    @field_validator("start_date")
    @classmethod
    def _v_start_date(cls, v: str) -> str:
        v = (v or "").strip()
        if v and not re.match(r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$", v):
            raise ValueError("运行起始日格式必须为 YYYY-MM-DD")
        return v

    @field_validator("symbols")
    @classmethod
    def _v_symbols(cls, v: list[str]) -> list[str]:
        return _clean_str_list(v, max_items=20)

    @field_validator("tags")
    @classmethod
    def _v_tags(cls, v: list[str]) -> list[str]:
        return _clean_str_list(v, max_items=10, max_len=20)

    @field_validator("master_account", "provider_name", "strategy_type")
    @classmethod
    def _v_strip(cls, v: str) -> str:
        return (v or "").strip()


class SignalIn(_SignalFields):
    pass


class SignalPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    code: str | None = Field(default=None, min_length=2, max_length=40, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    status: Literal["draft", "raising", "running", "paused", "offline"] | None = None
    broker_id: int | None = None
    master_account: str | None = Field(default=None, max_length=64)
    pamm_url: str | None = Field(default=None, max_length=500)
    logo_url: str | None = Field(default=None, max_length=500)
    provider: Literal["platform", "third_party", "other"] | None = None
    provider_name: str | None = Field(default=None, max_length=80)
    strategy_type: str | None = Field(default=None, max_length=40)
    symbols: list[str] | None = Field(default=None, max_length=20)
    risk_level: Literal["low", "medium", "high"] | None = None
    start_date: str | None = Field(default=None, max_length=10)
    min_follow_amount: Decimal | None = Field(default=None, ge=0, le=Decimal("1000000000"))
    fee_note: str | None = Field(default=None, max_length=300)
    summary: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    notice: str | None = Field(default=None, max_length=4000)
    tags: list[str] | None = Field(default=None, max_length=10)
    sort_order: int | None = Field(default=None, ge=-100000, le=100000)
    base_capital: Decimal | None = Field(default=None, ge=1, le=Decimal("1000000000000"))
    platform_share_pct: Decimal | None = Field(default=None, ge=0, le=100)
    # 运营/审核字段（仅超管可改：软隐藏、验证等级、EA 声明、自动标签）
    discoverable: bool | None = None
    verification_level: Literal["L0", "L1", "L2", "L3"] | None = None
    ea_declared: Literal["", "ea", "manual", "mixed"] | None = None
    flags: list[str] | None = Field(default=None, max_length=20)
    stat_return_total: Decimal | None = Field(default=None, ge=-100, le=100000)
    stat_return_1m: Decimal | None = Field(default=None, ge=-100, le=100000)
    stat_return_3m: Decimal | None = Field(default=None, ge=-100, le=100000)
    stat_return_6m: Decimal | None = Field(default=None, ge=-100, le=100000)
    stat_return_12m: Decimal | None = Field(default=None, ge=-100, le=100000)
    stat_max_drawdown: Decimal | None = Field(default=None, ge=0, le=100)
    stat_win_rate: Decimal | None = Field(default=None, ge=0, le=100)
    stat_running_days: int | None = Field(default=None, ge=0, le=100000)
    stat_followers: int | None = Field(default=None, ge=0, le=100000000)
    stat_aum: Decimal | None = Field(default=None, ge=0, le=Decimal("1000000000000"))

    @field_validator("code", mode="before")
    @classmethod
    def _v_sig_code(cls, v):
        return v.strip().lower() if isinstance(v, str) else v

    @field_validator("pamm_url", "logo_url")
    @classmethod
    def _v_sig_url(cls, v):
        return _check_url(v.strip()) if isinstance(v, str) else v

    @field_validator("start_date")
    @classmethod
    def _v_start_date(cls, v):
        if v is None:
            return v
        v = v.strip()
        if v and not re.match(r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$", v):
            raise ValueError("运行起始日格式必须为 YYYY-MM-DD")
        return v

    @field_validator("symbols")
    @classmethod
    def _v_symbols(cls, v):
        return _clean_str_list(v, max_items=20) if v is not None else v

    @field_validator("tags")
    @classmethod
    def _v_tags(cls, v):
        return _clean_str_list(v, max_items=10, max_len=20) if v is not None else v

    @field_validator("master_account", "provider_name", "strategy_type")
    @classmethod
    def _v_strip(cls, v):
        return (v or "").strip() if isinstance(v, str) else v


class SignalSharePatch(BaseModel):
    """信号源分成台账：标记线下结算 / 恢复未结算。"""

    status: Literal["accrued", "settled"]
    note: str | None = Field(default=None, max_length=200)


# ============ 信号源会员自助上架（P1，走 RLS 租户会话） ============
class _MemberSignalBase(BaseModel):
    """会员可写的信号字段白名单基类：`extra="forbid"` —— 传白名单外字段（code/status/
    tenant_id/owner_user_id/platform_share_pct/stat_* 等）直接 422，而不是静默忽略。"""

    model_config = ConfigDict(extra="forbid")

    @field_validator("pamm_url", "logo_url", check_fields=False)
    @classmethod
    def _v_url(cls, v):
        return _check_url(v.strip()) if isinstance(v, str) else v

    @field_validator("start_date", check_fields=False)
    @classmethod
    def _v_start_date(cls, v):
        if v is None:
            return v
        v = v.strip()
        if v and not re.match(r"^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$", v):
            raise ValueError("运行起始日格式必须为 YYYY-MM-DD")
        return v

    @field_validator("symbols", check_fields=False)
    @classmethod
    def _v_symbols(cls, v):
        return _clean_str_list(v, max_items=20) if v is not None else v

    @field_validator("tags", check_fields=False)
    @classmethod
    def _v_tags(cls, v):
        return _clean_str_list(v, max_items=10, max_len=20) if v is not None else v

    @field_validator("master_account", "strategy_type", check_fields=False)
    @classmethod
    def _v_strip(cls, v):
        return (v or "").strip() if isinstance(v, str) else v


class MemberSignalIn(_MemberSignalBase):
    """会员创建信号草稿（`code`/`status`/归属/分成比例/业绩字段均由系统控制，不可传）。"""

    name: str = Field(min_length=1, max_length=80)
    broker_id: int | None = None
    master_account: str = Field(default="", max_length=64)
    pamm_url: str = Field(default="", max_length=500)
    logo_url: str = Field(default="", max_length=500)
    strategy_type: str = Field(default="", max_length=40)
    symbols: list[str] = Field(default_factory=list, max_length=20)
    risk_level: Literal["low", "medium", "high"] = "medium"
    start_date: str = Field(default="", max_length=10)
    min_follow_amount: Decimal = Field(default=Decimal("0"), ge=0, le=Decimal("1000000000"))
    fee_note: str = Field(default="", max_length=300)
    summary: str = Field(default="", max_length=300)
    description: str = Field(default="", max_length=4000)
    notice: str = Field(default="", max_length=4000)
    tags: list[str] = Field(default_factory=list, max_length=10)
    base_capital: Decimal = Field(default=Decimal("10000"), ge=1, le=Decimal("1000000000000"))


class MemberSignalPatch(_MemberSignalBase):
    """会员编辑草稿信号（只允许白名单字段；只有草稿状态可改）。"""

    name: str | None = Field(default=None, min_length=1, max_length=80)
    broker_id: int | None = None
    master_account: str | None = Field(default=None, max_length=64)
    pamm_url: str | None = Field(default=None, max_length=500)
    logo_url: str | None = Field(default=None, max_length=500)
    strategy_type: str | None = Field(default=None, max_length=40)
    symbols: list[str] | None = Field(default=None, max_length=20)
    risk_level: Literal["low", "medium", "high"] | None = None
    start_date: str | None = Field(default=None, max_length=10)
    min_follow_amount: Decimal | None = Field(default=None, ge=0, le=Decimal("1000000000"))
    fee_note: str | None = Field(default=None, max_length=300)
    summary: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=4000)
    notice: str | None = Field(default=None, max_length=4000)
    tags: list[str] | None = Field(default=None, max_length=10)
    base_capital: Decimal | None = Field(default=None, ge=1, le=Decimal("1000000000000"))


class MemberSignalStatusIn(BaseModel):
    """会员作者对「审核通过」的信号做自助状态动作：pause（暂停）/ resume（恢复）/ offline（下架）。"""

    action: Literal["pause", "resume", "offline"]


class SignalReviewIn(BaseModel):
    """超管审核动作：approve（通过并上架）/ reject（要求修改，必须写原因）。"""

    action: Literal["approve", "reject"]
    reason: str = Field(default="", max_length=500)


# ============ 信号广场治理（P1 第三批）：实名 / 举报 / 评价 / 平台参数 ============
class VerificationIn(BaseModel):
    """会员提交实名认证（证件号只用于校验格式，接口永远只回掩码）。"""

    real_name: str = Field(min_length=2, max_length=30)
    id_no: str = Field(min_length=18, max_length=18)

    @field_validator("real_name", "id_no")
    @classmethod
    def _v_strip(cls, v: str) -> str:
        return (v or "").strip()

    @field_validator("id_no")
    @classmethod
    def _v_id_no(cls, v: str) -> str:
        # 18 位居民身份证格式（地区码 + 出生日 + 顺序码 + 校验位）；不联网核验真伪，真伪靠人工审核
        if not re.match(r"^[1-9]\d{5}(19|20)\d{2}(0[1-9]|1[0-2])(0[1-9]|[12]\d|3[01])\d{3}[\dXx]$", v):
            raise ValueError("身份证号格式不正确（应为 18 位）")
        return v.upper()


class VerificationReviewIn(BaseModel):
    """超管审核实名：approve 通过 / reject 驳回（必须写原因）。"""

    action: Literal["approve", "reject"]
    reason: str = Field(default="", max_length=200)


class SignalReportIn(BaseModel):
    """成员举报信号（民法典 1197 通知-处置入口）。"""

    kind: Literal["spam", "fraud", "misleading", "other"] = "other"
    detail: str = Field(default="", max_length=1000)


class SignalReportHandleIn(BaseModel):
    """超管处置举报：dismiss 忽略 / warn 警告 / offline 下架（下架同时置信号 offline + 强制隐藏）。"""

    action: Literal["dismiss", "warn", "offline"]
    note: str = Field(default="", max_length=500)


class SignalRatingIn(BaseModel):
    """成员给信号评分（1~5 分 + 可选评语；同一人同一信号只有一条，重复提交=更新）。"""

    score: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=500)


class PlatformSettingIn(BaseModel):
    """超管改平台参数（key 走路径参数，value 是 JSON 标量/列表）。"""

    value: Any
    note: str = Field(default="", max_length=200)


class SignalEventItemIn(BaseModel):
    """漏斗埋点单条事件。signal 必须是已上架且可发现的公开信号，非法项服务端静默跳过。"""

    signal_id: int
    event_type: Literal["square_view", "detail_view", "follow_click", "cooperation_contact"]


class SignalEventBatchIn(BaseModel):
    """漏斗埋点批量上报（≤50 条）。session_id 是前端会话随机 id（UUID），服务端只留 sha256 前 16 位。"""

    session_id: str = Field(min_length=8, max_length=64)
    items: list[SignalEventItemIn] = Field(min_length=1, max_length=50)


class RiskDisclosureAckIn(BaseModel):
    """勾选风险揭示书（G3）：必须带上用户读到的版本号，旧页面提交旧版本 → 409。"""

    version: str = Field(min_length=1, max_length=16)


# ============ 接入实例（步骤 5） ============
def _check_regex(v: str, name: str) -> str:
    try:
        re.compile(v)
    except re.error as exc:
        raise ValueError(f"{name} 不是合法正则：{exc}") from exc
    return v


class ConnectionIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["mt5", "pamm_api"] = "mt5"
    tenant_id: int
    broker_id: int
    master_account: str = Field(default="", max_length=64)
    mt5_server: str = Field(default="", max_length=80)
    fee_rate: Decimal = Field(default=Decimal("0.20"), gt=0, le=1)
    comment_regex: str = Field(default=r"(?i)(performance|profit\s*fee|pamm|业绩费)", max_length=200)
    investor_login_regex: str = Field(default=r"(\d{5,})", max_length=120)
    deal_types: list[int] = Field(default_factory=lambda: [2], min_length=1, max_length=8)
    hwm_flag: bool = True
    note: str = Field(default="", max_length=300)
    enabled: bool = True
    issue_key: bool = True  # 创建时同时签发绑定该实例的 API 凭证（明文只返回一次）

    @field_validator("master_account", "mt5_server", "name")
    @classmethod
    def _v_strip_cols(cls, v: str) -> str:
        return (v or "").strip()

    @field_validator("comment_regex")
    @classmethod
    def _v_cregex(cls, v: str) -> str:
        return _check_regex(v, "comment_regex")

    @field_validator("investor_login_regex")
    @classmethod
    def _v_iregex(cls, v: str) -> str:
        return _check_regex(v, "investor_login_regex")

    @field_validator("deal_types")
    @classmethod
    def _v_deal_types(cls, v: list[int]) -> list[int]:
        for t in v:
            if t < 0 or t > 32:
                raise ValueError("deal_types 每项必须在 0~32 之间")
        return list(dict.fromkeys(v))


class ConnectionPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    kind: Literal["mt5", "pamm_api"] | None = None
    tenant_id: int | None = None
    broker_id: int | None = None
    master_account: str | None = Field(default=None, max_length=64)
    mt5_server: str | None = Field(default=None, max_length=80)
    fee_rate: Decimal | None = Field(default=None, gt=0, le=1)
    comment_regex: str | None = Field(default=None, max_length=200)
    investor_login_regex: str | None = Field(default=None, max_length=120)
    deal_types: list[int] | None = Field(default=None, min_length=1, max_length=8)
    hwm_flag: bool | None = None
    note: str | None = Field(default=None, max_length=300)
    enabled: bool | None = None

    @field_validator("master_account", "mt5_server", "name")
    @classmethod
    def _v_strip_cols(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("comment_regex")
    @classmethod
    def _v_cregex(cls, v):
        return _check_regex(v, "comment_regex") if isinstance(v, str) else v

    @field_validator("investor_login_regex")
    @classmethod
    def _v_iregex(cls, v):
        return _check_regex(v, "investor_login_regex") if isinstance(v, str) else v

    @field_validator("deal_types")
    @classmethod
    def _v_deal_types(cls, v):
        if v is None:
            return v
        for t in v:
            if t < 0 or t > 32:
                raise ValueError("deal_types 每项必须在 0~32 之间")
        return list(dict.fromkeys(v))
