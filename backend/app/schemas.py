"""请求/响应模型。金额字段一律 Decimal（pydantic 从字符串解析，避免 float 误差）。"""
import re
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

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


class BrokerIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    code: str = Field(min_length=2, max_length=40, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    logo_url: str = Field(default="", max_length=500)
    website: str = Field(default="", max_length=300)
    access_modes: list[str] = Field(default_factory=list, max_length=8)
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
