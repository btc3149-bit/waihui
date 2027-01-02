"""数据模型。所有业务表从第一天带 tenant_id，租户间绝对隔离。"""
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base

MONEY = Numeric(20, 8)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Tenant(Base):
    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="active")  # active | disabled
    platform_route: Mapped[str] = mapped_column(String(16), default="escrow")  # cascade | escrow
    billing_plan: Mapped[str] = mapped_column(String(16), default="free")  # free | pro | enterprise
    max_members: Mapped[int] = mapped_column(Integer, default=1000)  # 配额：最大推广员数
    max_nodes: Mapped[int] = mapped_column(Integer, default=10000)  # 配额：最大节点数
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int | None] = mapped_column(ForeignKey("tenants.id"), nullable=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # super_admin | tenant_leader | promoter
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    display_name: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(16), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MemberNode(Base):
    """推广身份节点：一人一节点；父节点注册时锁定不可变；交易账户挂节点不占树位。"""

    __tablename__ = "member_nodes"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", name="uq_node_tenant_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("member_nodes.id"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="active")
    suspect: Mapped[bool] = mapped_column(Boolean, default=False)  # 同源识别命中的关联壳账户
    tier: Mapped[str] = mapped_column(String(16), default="Regular")  # Regular | Silver | Gold
    tier_qualified_amount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))  # 累计业绩额（用于晋级判定）
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TradingAccount(Base):
    __tablename__ = "trading_accounts"
    __table_args__ = (UniqueConstraint("tenant_id", "broker", "account_no", name="uq_acct_tenant_broker_no"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    member_node_id: Mapped[int] = mapped_column(ForeignKey("member_nodes.id"), nullable=False, index=True)
    broker: Mapped[str] = mapped_column(String(64), nullable=False)
    account_no: Mapped[str] = mapped_column(String(64), nullable=False)
    master_account: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(16), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Settlement(Base):
    """一张统一结算单（券商无关）。external_ref 用于 connector 推送幂等。"""

    __tablename__ = "settlements"
    __table_args__ = (UniqueConstraint("tenant_id", "external_ref", name="uq_settlement_tenant_ref"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    period: Mapped[str] = mapped_column(String(7), nullable=False, index=True)  # YYYY-MM
    broker: Mapped[str] = mapped_column(String(64), nullable=False)
    master_account: Mapped[str] = mapped_column(String(64), default="")
    source: Mapped[str] = mapped_column(String(16), default="manual")  # manual | csv | mt5 | pamm_api
    external_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)  # connector 幂等键
    status: Mapped[str] = mapped_column(String(16), default="imported")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SettlementItem(Base):
    __tablename__ = "settlement_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    settlement_id: Mapped[int] = mapped_column(ForeignKey("settlements.id"), nullable=False, index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    period: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    investor_account_no: Mapped[str] = mapped_column(String(64), nullable=False)
    member_node_id: Mapped[int] = mapped_column(ForeignKey("member_nodes.id"), nullable=False, index=True)
    net_profit: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    performance_fee: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    hwm_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SettlementAdjustment(Base):
    __tablename__ = "settlement_adjustments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    settlement_id: Mapped[int] = mapped_column(ForeignKey("settlements.id"), nullable=False, index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    period: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    member_node_id: Mapped[int] = mapped_column(ForeignKey("member_nodes.id"), nullable=False)
    type: Mapped[str] = mapped_column(String(32), default="correction")  # withdrawal_reversal | settlement_correction | correction
    amount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))  # 负数 = 回冲
    related_period: Mapped[str | None] = mapped_column(String(7), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class RuleConfig(Base):
    """计酬参数表。tenant_id 为空 = 平台默认模板；否则为租户覆盖。"""

    __tablename__ = "rule_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int | None] = mapped_column(ForeignKey("tenants.id"), nullable=True, unique=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class CommissionEntry(Base):
    """佣金明细（台账）。kind: grade | matching | adjustment。"""

    __tablename__ = "commission_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    period: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    broker: Mapped[str | None] = mapped_column(String(64), nullable=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    beneficiary_node_id: Mapped[int] = mapped_column(ForeignKey("member_nodes.id"), nullable=False, index=True)
    source_node_id: Mapped[int | None] = mapped_column(ForeignKey("member_nodes.id"), nullable=True)
    generation: Mapped[int | None] = mapped_column(Integer, nullable=True)
    base_amount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    rate: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    amount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    status: Mapped[str] = mapped_column(String(16), default="payable")  # payable | paid | applied
    payout_batch_id: Mapped[int | None] = mapped_column(ForeignKey("payout_batches.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CarryForward(Base):
    """负调整结转余额（>=0，表示待冲抵的未来佣金）。"""

    __tablename__ = "carry_forwards"
    __table_args__ = (UniqueConstraint("tenant_id", "member_node_id", name="uq_cf_tenant_node"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    member_node_id: Mapped[int] = mapped_column(ForeignKey("member_nodes.id"), nullable=False)
    debt: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PeriodStatement(Base):
    """成员月结单。"""

    __tablename__ = "period_statements"
    __table_args__ = (UniqueConstraint("tenant_id", "period", "member_node_id", name="uq_stmt_tenant_period_node"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    period: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    member_node_id: Mapped[int] = mapped_column(ForeignKey("member_nodes.id"), nullable=False, index=True)
    grade_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    matching_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    leadership_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))  # 领导奖池（Gold）
    adjustment_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    offset_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    payable: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    debt_balance: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PeriodSummary(Base):
    """租户周期汇总：池子、拨出、残差。"""

    __tablename__ = "period_summaries"
    __table_args__ = (UniqueConstraint("tenant_id", "period", name="uq_summary_tenant_period"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    period: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    pool_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    grade_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    matching_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    leadership_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))  # 领导奖池（Gold）
    adjustment_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    offset_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    payable_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    residual_total: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))  # 归租户（团队长）
    computed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PayoutAddress(Base):
    __tablename__ = "payout_addresses"
    __table_args__ = (UniqueConstraint("tenant_id", "member_node_id", name="uq_pa_tenant_node"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    member_node_id: Mapped[int] = mapped_column(ForeignKey("member_nodes.id"), nullable=False)
    chain: Mapped[str] = mapped_column(String(16), default="TRC20")
    active_address: Mapped[str | None] = mapped_column(String(128), nullable=True)
    pending_address: Mapped[str | None] = mapped_column(String(128), nullable=True)
    pending_chain: Mapped[str | None] = mapped_column(String(16), nullable=True)
    pending_effective_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PayoutBatch(Base):
    __tablename__ = "payout_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    period: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    broker: Mapped[str | None] = mapped_column(String(64), nullable=True)
    channel: Mapped[str] = mapped_column(String(16), default="manual")  # manual | exchange | hot_wallet
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft | executed | cancelled
    total_amount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    executed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    tx_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)


class PayoutItem(Base):
    __tablename__ = "payout_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("payout_batches.id"), nullable=False, index=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    statement_id: Mapped[int] = mapped_column(ForeignKey("period_statements.id"), nullable=False, index=True)
    member_node_id: Mapped[int] = mapped_column(ForeignKey("member_nodes.id"), nullable=False)
    chain: Mapped[str] = mapped_column(String(16), default="TRC20")  # TRC20 | ERC20 | BEP20
    address: Mapped[str] = mapped_column(String(128), nullable=False)
    amount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | paid | failed | cancelled
    is_first_payout: Mapped[bool] = mapped_column(Boolean, default=False)
    tx_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True)  # 交易所提币单号
    error: Mapped[str | None] = mapped_column(String(256), nullable=True)


class TenantExchangeConfig(Base):
    """租户的交易所提币配置。API Key/Secret 用 PAYOUT_ENC_KEY 加密存储，接口只返回掩码。"""

    __tablename__ = "tenant_exchange_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, unique=True)
    exchange: Mapped[str] = mapped_column(String(16), default="binance")
    api_key_enc: Mapped[str] = mapped_column(Text, default="")
    api_secret_enc: Mapped[str] = mapped_column(Text, default="")
    network: Mapped[str] = mapped_column(String(16), default="TRC20")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PlatformSettlement(Base):
    """平台↔团队长的 20% 结算（两条 20% 的平台侧）。"""

    __tablename__ = "platform_settlements"
    __table_args__ = (UniqueConstraint("tenant_id", "period", name="uq_ps_tenant_period"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    period: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    route: Mapped[str] = mapped_column(String(16), default="escrow")
    customer_profit: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    platform_share: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))  # 客户利润的 20%
    tenant_pool: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))  # 团队计酬池（结算单业绩费合计）
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | reconciled | paid
    # cascade 路线（券商自动分成）：平台只对账——记录券商侧上报数与本系统算出的差异
    reported_platform_share: Mapped[Decimal | None] = mapped_column(MONEY, nullable=True)
    reported_tenant_pool: Mapped[Decimal | None] = mapped_column(MONEY, nullable=True)
    reconcile_diff: Mapped[Decimal | None] = mapped_column(MONEY, nullable=True)
    reconciled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reconcile_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RiskFlag(Base):
    __tablename__ = "risk_flags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # shared_address
    member_node_id: Mapped[int] = mapped_column(ForeignKey("member_nodes.id"), nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(16), default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TierHistory(Base):
    """晋级记录（三期模块 13）：节点 tier 变化时留痕（同节点同周期同结果不重复记）。"""

    __tablename__ = "tier_histories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    member_node_id: Mapped[int] = mapped_column(ForeignKey("member_nodes.id"), nullable=False, index=True)
    period: Mapped[str | None] = mapped_column(String(7), nullable=True)
    from_tier: Mapped[str] = mapped_column(String(16), nullable=False)
    to_tier: Mapped[str] = mapped_column(String(16), nullable=False)
    qualified_amount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TenantApiCredential(Base):
    __tablename__ = "tenant_api_credentials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    key_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="active")  # active | revoked
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # 最近一次被 connector 使用
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int | None] = mapped_column(ForeignKey("tenants.id"), nullable=True, index=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Broker(Base):
    """券商接入目录（平台级目录，全租户只读可见，仅平台超管维护）。

    与历史自由文本 broker（结算单/交易账户上的字符串）并存：
    目录里的 name 作为可选下拉建议值，历史数据不做强制外键。
    """

    __tablename__ = "brokers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    logo_url: Mapped[str] = mapped_column(String(500), default="")
    website: Mapped[str] = mapped_column(String(300), default="")
    access_modes: Mapped[list] = mapped_column(JSON, default=list)  # mt5 | pamm_api | csv | manual
    # 合作券商：True = 分成/跟单变现口径只认这些券商的流水；False = 仅业绩采集展示（采集开放、跟单收口）
    is_partner: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(16), default="enabled")  # enabled | disabled
    description: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Exchange(Base):
    """交易所接入目录（平台级目录，全租户只读可见，仅平台超管维护）。"""

    __tablename__ = "exchanges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    logo_url: Mapped[str] = mapped_column(String(500), default="")
    website: Mapped[str] = mapped_column(String(300), default="")
    payout_chains: Mapped[list] = mapped_column(JSON, default=list)  # TRC20 | ERC20 | BEP20
    status: Mapped[str] = mapped_column(String(16), default="enabled")  # enabled | disabled
    description: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SignalSource(Base):
    """信号源（平台级目录，仅平台超管上架/维护，全平台成员可见）。

    会员「选择信号源」= 跳转到信号源绑定的券商 PAMM 分享链接（pamm_url，外部页面）。
    master_account 用于后续按结算流水自动聚合业绩（步骤 3）；业绩字段先预留并支持人工录入兜底。
    """

    __tablename__ = "signal_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # 归属（2027-01 会员自助上架）：NULL = 平台自营（仅超管维护，RLS 只读）；非 NULL = 租户/会员所有，可由该租户会话写入
    tenant_id: Mapped[int | None] = mapped_column(ForeignKey("tenants.id"), nullable=True, index=True)
    owner_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    # 归属种类（2027-01 P1）：platform = 平台自营；member = 会员作者（不要污染 provider 字段）
    owner_kind: Mapped[str] = mapped_column(String(16), default="platform")  # platform | member
    # 审核状态机（P1）：none（会员草稿未提交）| pending（待审核）| approved（已通过）| rejected（要求修改/驳回）
    review_status: Mapped[str] = mapped_column(String(16), default="approved")
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reject_reason: Mapped[str] = mapped_column(String(500), default="")
    # 验证等级 L0~L3（P2 自动判定；P1 先落列，存量平台默认 L2、会员默认 L0）
    verification_level: Mapped[str] = mapped_column(String(4), default="L2")
    # 软隐藏：false = 不进广场/榜单，但仍可直链访问（审核通过后不达标/停更观察用）
    discoverable: Mapped[bool] = mapped_column(Boolean, default=True)
    ea_declared: Mapped[str] = mapped_column(String(16), default="")  # ea | manual | mixed | ''
    # 修订号（每次提交/审核动作 +1，同时写 signal_reviews 快照）
    version: Mapped[int] = mapped_column(Integer, default=1)
    stale_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    flags: Mapped[list] = mapped_column(JSON, default=list)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft | raising | running | paused | offline
    broker_id: Mapped[int | None] = mapped_column(ForeignKey("brokers.id"), nullable=True, index=True)
    master_account: Mapped[str] = mapped_column(String(64), default="")
    pamm_url: Mapped[str] = mapped_column(String(500), default="")
    logo_url: Mapped[str] = mapped_column(String(500), default="")
    provider: Mapped[str] = mapped_column(String(16), default="platform")  # platform | third_party | other
    provider_name: Mapped[str] = mapped_column(String(80), default="")
    strategy_type: Mapped[str] = mapped_column(String(40), default="")
    symbols: Mapped[list] = mapped_column(JSON, default=list)
    risk_level: Mapped[str] = mapped_column(String(8), default="medium")  # low | medium | high
    start_date: Mapped[str] = mapped_column(String(10), default="")  # YYYY-MM-DD
    min_follow_amount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))
    fee_note: Mapped[str] = mapped_column(String(300), default="")
    summary: Mapped[str] = mapped_column(String(300), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    notice: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[list] = mapped_column(JSON, default=list)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    base_capital: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("10000"))  # 业绩计算基准资金
    platform_share_pct: Mapped[Decimal] = mapped_column(Numeric(8, 4), default=Decimal("0"))  # 信号源分成比例（占平台 20% 服务费的 %）
    # 业绩（步骤 3 自动计算；stats_source = none | manual | auto）
    stat_return_total: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    stat_return_1m: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    stat_return_3m: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    stat_return_6m: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    stat_return_12m: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    stat_max_drawdown: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    stat_win_rate: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    stat_running_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stat_followers: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stat_aum: Mapped[Decimal | None] = mapped_column(MONEY, nullable=True)
    stats_source: Mapped[str] = mapped_column(String(16), default="none")
    # 历史业绩导入（P2 导入认证）：none | imported_unverified | imported_verified（由超管核验驱动）
    history_source: Mapped[str] = mapped_column(String(24), default="none")
    stats_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    equity_curve: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SignalReview(Base):
    """信号源上架审核记录（P1）：每次 submit / approve / reject / pause / resume / offline / restore 一行。

    - 平台级留证表：超管（superuser）写；`tenant_id` 冗余自信号源（平台自营为 NULL）。
    - RLS：forex_app 只 SELECT 且仅限本租户行（`tenant_id IS NOT NULL AND app_tenant_matches(tenant_id)`），
      平台自营审核记录（tenant_id NULL）租户侧不可见；不授予 INSERT/UPDATE/DELETE。
    """

    __tablename__ = "signal_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    signal_source_id: Mapped[int] = mapped_column(ForeignKey("signal_sources.id"), nullable=False, index=True)
    tenant_id: Mapped[int | None] = mapped_column(ForeignKey("tenants.id"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reason: Mapped[str] = mapped_column(String(500), default="")
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MemberVerification(Base):
    """会员实名认证（P1，§8 第 4 项）：提交审核前必须 `status=verified`。

    - 证件信息 Fernet 加密存（复用 `PAYOUT_ENC_KEY`，同 `tenant_exchange_configs.api_key_enc` 惯例），
      接口只回掩码（`*_masked`），明文永不出接口。
    - RLS（双保险）：租户会话只能 INSERT / UPDATE `status='pending'` 的行 → **会员无法自我认证**；
      `verified / rejected` 只由超管（superuser）写。不授 DELETE。
    """

    __tablename__ = "member_verifications"
    __table_args__ = (UniqueConstraint("tenant_id", "user_id", name="uq_member_verification_tenant_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    real_name_enc: Mapped[str] = mapped_column(String(512), default="")
    id_no_enc: Mapped[str] = mapped_column(String(512), default="")
    real_name_masked: Mapped[str] = mapped_column(String(32), default="")
    id_no_masked: Mapped[str] = mapped_column(String(32), default="")
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | verified | rejected
    reject_reason: Mapped[str] = mapped_column(String(200), default="")
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SignalRevision(Base):
    """信号源修订记录（P1）：作者编辑草稿时留旧值/新值（diff）+ 快照，append-only。

    租户表：RLS 只允许同租户 SELECT / INSERT；不授 UPDATE / DELETE（留证不可改）。
    平台自营信号 `tenant_id IS NULL`（超管维护），租户侧不可见。
    """

    __tablename__ = "signal_revisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    signal_source_id: Mapped[int] = mapped_column(ForeignKey("signal_sources.id"), nullable=False, index=True)
    tenant_id: Mapped[int | None] = mapped_column(ForeignKey("tenants.id"), nullable=True, index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    changed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    changed_fields: Mapped[list] = mapped_column(JSON, default=list)
    diff: Mapped[dict] = mapped_column(JSON, default=dict)
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    reason: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SignalReport(Base):
    """信号源举报（P1，民法典 1197 通知-处置）：租户侧提交与查看本租户举报，
    处置（忽略 / 警告 / 下架）由超管（superuser）完成并写审计。

    RLS：SELECT 同租户；INSERT 限同租户且 `status='open'`（会员不能自建已处置记录）；
    不授 UPDATE / DELETE（处置只走超管）。
    """

    __tablename__ = "signal_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    signal_source_id: Mapped[int] = mapped_column(ForeignKey("signal_sources.id"), nullable=False, index=True)
    reporter_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(16), default="other")  # spam | fraud | misleading | other
    detail: Mapped[str] = mapped_column(String(1000), default="")
    status: Mapped[str] = mapped_column(String(16), default="open")  # open | dismissed | actioned
    handled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    action: Mapped[str] = mapped_column(String(24), default="")  # dismiss | warn | offline
    note: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SignalRating(Base):
    """信号源评价（P1）：只有「本租户有该 master 结算流水」的成员可评（服务层校验）；
    每人每信号一条（可改）；对外只暴露汇总与匿名条目。

    RLS：`FOR ALL` 同租户（租户会话只能读写本租户评价）；不授 DELETE。
    """

    __tablename__ = "signal_ratings"
    __table_args__ = (UniqueConstraint("signal_source_id", "user_id", name="uq_signal_rating_signal_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    signal_source_id: Mapped[int] = mapped_column(ForeignKey("signal_sources.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    score: Mapped[int] = mapped_column(Integer, default=5)
    comment: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class PlatformSetting(Base):
    """平台级参数（P1）：key/value JSON —— 会员上架开关、实名开关、机审追加词库等。

    读：全租户只读（`USING (true)`）；写：仅超管（superuser，绕过 RLS）。
    默认值在 `app/engine/platform_settings.py` 的 `DEFAULTS`，表里没有行就走默认。
    """

    __tablename__ = "platform_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[object | None] = mapped_column(JSON, nullable=True, default=None)
    note: Mapped[str] = mapped_column(String(200), default="")
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class RiskDisclosureAck(Base):
    """风险揭示书确认留痕（P1 第四批，合规缓解 G3）：未勾选前信号广场只给目录级信息。

    一行 = 一个用户对一个版本的一次确认（`user_id + version` 唯一；文本升级换 `version` 后旧确认失效）。
    留痕四要素：`user_id` / `version` / `created_at` / `ip`。append-only，不授 UPDATE / DELETE。

    RLS：同租户 SELECT + INSERT（`tenant_id IS NOT NULL AND app_tenant_matches(tenant_id)`）。
    """

    __tablename__ = "risk_disclosure_acks"
    __table_args__ = (UniqueConstraint("user_id", "version", name="uq_risk_ack_user_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(16), nullable=False)
    ip: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SignalImportStatement(Base):
    """历史业绩导入留证（P2 导入认证）：作者上传历史对账单 CSV，SHA256 留证，超管人工核验。

    - **不进 settlements**：导入业绩只做展示层（`signal_sources.history_source` 徽章），不污染分成口径。
    - 防伪三道：文件 SHA256 留档（同信号同哈希去重）、解析结果与平台已有结算流水重叠月交叉比对
      （不一致记入 `anomalies` 供核验参考）、异常检测（单月收益率相对 base_capital > 15%、月份断档）。
    - 核验状态机：pending → verified / rejected（只由超管经 admin 引擎写）。
    - RLS：同租户 SELECT + INSERT；REVOKE UPDATE, DELETE（核验不可由租户侧改动）。
    """

    __tablename__ = "signal_import_statements"
    __table_args__ = (UniqueConstraint("signal_source_id", "file_hash", name="uq_import_stmt_sig_hash"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    signal_source_id: Mapped[int] = mapped_column(ForeignKey("signal_sources.id"), nullable=False, index=True)
    uploader_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    file_name: Mapped[str] = mapped_column(String(200), default="")
    file_type: Mapped[str] = mapped_column(String(16), default="csv")  # csv（html/pdf 留位，P1 只解析 csv）
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    period_start: Mapped[str] = mapped_column(String(7), default="")
    period_end: Mapped[str] = mapped_column(String(7), default="")
    parsed: Mapped[dict] = mapped_column(JSON, default=dict)
    anomalies: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | verified | rejected
    reject_reason: Mapped[str] = mapped_column(String(500), default="")
    verified_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SignalEvent(Base):
    """信号曝光/转化事件（P2-1 漏斗埋点）：append-only，只增不改不删。

    - 事件类型：square_view（广场卡片曝光）/ detail_view（详情页访问）/
      follow_click（PAMM 跟单按钮点击）/ cooperation_contact（非合作信号「合作开户咨询」点击）；
    - 去重：同 (signal_source_id, event_type, session_hash, day) 唯一索引，服务端幂等（撞索引静默吞掉）；
    - session_hash = sha256(前端会话随机 id)[:16]，原始标识不落库；
    - super_admin 的上报不记录（漏斗口径只算真实租户用户）；
    - RLS：forex_app 仅 SELECT + INSERT（REVOKE UPDATE/DELETE，迁移 §10）。
    """

    __tablename__ = "signal_events"
    __table_args__ = (
        UniqueConstraint("signal_source_id", "event_type", "session_hash", "day", name="uq_signal_event_dedup"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[int | None] = mapped_column(ForeignKey("tenants.id"), nullable=True, index=True)
    signal_source_id: Mapped[int] = mapped_column(ForeignKey("signal_sources.id"), nullable=False, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(24), nullable=False)
    session_hash: Mapped[str] = mapped_column(String(16), nullable=False)
    day: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SignalShare(Base):
    """信号源分成台账（步骤 4）：平台 20% 服务费中单列给信号源的分成，平台级台账，线下结算。

    每个（信号源, 周期）一行；按「券商名称 + master 账户」跨租户匹配结算明细：
    平台服务费 = 匹配流水的客户利润 × 20%（与平台结算单同口径）；信号源分成 = 平台服务费 × 分成比例%；
    平台留存 = 平台服务费 - 信号源分成。不影响团队计酬池与 99% 封顶。
    """

    __tablename__ = "signal_shares"
    __table_args__ = (UniqueConstraint("signal_source_id", "period", name="uq_signal_share_signal_period"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    signal_source_id: Mapped[int] = mapped_column(ForeignKey("signal_sources.id"), nullable=False, index=True)
    signal_code: Mapped[str] = mapped_column(String(40), default="")
    signal_name: Mapped[str] = mapped_column(String(80), default="")
    period: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    broker_name: Mapped[str] = mapped_column(String(80), default="")
    master_account: Mapped[str] = mapped_column(String(64), default="")
    customer_profit: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))  # 匹配流水的客户利润合计
    platform_fee: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))  # 平台 20% 服务费中归属该信号源的部分
    share_pct: Mapped[Decimal] = mapped_column(Numeric(8, 4), default=Decimal("0"))  # 分成比例（% of platform_fee）
    share_amount: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))  # 信号源分成
    platform_retained: Mapped[Decimal] = mapped_column(MONEY, default=Decimal("0"))  # 平台留存
    details: Mapped[list] = mapped_column(JSON, default=list)  # 按租户明细
    status: Mapped[str] = mapped_column(String(16), default="accrued")  # accrued 已计提 | settled 已线下结算
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    settled_note: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class BrokerConnection(Base):
    """接入实例（步骤 5）：超管在后台登记的一路真实对接（MT5 只读 connector / PAMM API），
    绑定「租户 + 券商 + master 账户 + API 凭证」，并记录 connector 的最近连接与最近推送（健康状态）。

    connector 只持 API Key + 本地 MT5 终端路径；券商/master/费率/注释正则等从
    GET /api/v1/connector/config 拉取（后台改完即生效）。
    """

    __tablename__ = "broker_connections"
    __table_args__ = (UniqueConstraint("tenant_id", "broker_id", "master_account", name="uq_conn_tenant_broker_master"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), default="mt5")  # mt5 | pamm_api
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenants.id"), nullable=False, index=True)
    broker_id: Mapped[int] = mapped_column(ForeignKey("brokers.id"), nullable=False, index=True)
    master_account: Mapped[str] = mapped_column(String(64), default="")
    mt5_server: Mapped[str] = mapped_column(String(80), default="")
    fee_rate: Mapped[Decimal] = mapped_column(Numeric(8, 4), default=Decimal("0.20"))
    comment_regex: Mapped[str] = mapped_column(String(200), default=r"(?i)(performance|profit\s*fee|pamm|业绩费)")
    investor_login_regex: Mapped[str] = mapped_column(String(120), default=r"(\d{5,})")
    deal_types: Mapped[list] = mapped_column(JSON, default=lambda: [2])
    hwm_flag: Mapped[bool] = mapped_column(Boolean, default=True)
    note: Mapped[str] = mapped_column(String(300), default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    credential_id: Mapped[int | None] = mapped_column(ForeignKey("tenant_api_credentials.id"), nullable=True, index=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_push_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_push_period: Mapped[str] = mapped_column(String(7), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
