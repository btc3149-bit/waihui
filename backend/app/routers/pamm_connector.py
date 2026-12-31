"""PAMM API connector 推送入口（三期模块 12）。

与 MT5 connector 类似，但 source=pamm_api，幂等键前缀 pamm:。
券商 PAMM API 就绪后，由券商侧或中间件拉取 PAMM 结算数据推送到此端点。
"""
import hashlib

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db, rls_enabled, set_tenant_context
from ..deps import audit
from ..engine.commission import compute_period
from ..engine.connections import touch_pushed, touch_seen
from ..models import Tenant, TenantApiCredential
from ..schemas import AdjustmentIn, ConnectorPushIn, SettlementItemIn
from ..engine.signal_stats import refresh_signal_stats_for_master
from .settlements import _do_import

router = APIRouter(prefix="/pamm", tags=["pamm-connector"])


def _tenant_and_cred(db: Session, api_key: str | None) -> tuple[Tenant, TenantApiCredential]:
    if not api_key:
        raise HTTPException(status_code=401, detail="缺少 X-API-Key")
    key_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
    cred = db.scalar(
        select(TenantApiCredential).where(
            TenantApiCredential.key_hash == key_hash,
            TenantApiCredential.status == "active",
        )
    )
    if cred is None:
        raise HTTPException(status_code=401, detail="API 凭证无效或已吊销")
    tenant = db.get(Tenant, cred.tenant_id)
    if tenant is None or tenant.status != "active":
        raise HTTPException(status_code=403, detail="租户已停用")
    return tenant, cred


@router.get("/whoami")
def whoami(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
):
    """PAMM connector 连通性自检；同时刷新凭证/接入实例最近连接时间。"""
    tenant, cred = _tenant_and_cred(db, x_api_key)
    if rls_enabled():
        set_tenant_context(db, tenant.id)
    touch_seen(db, cred)
    db.commit()
    return {"tenant_id": tenant.id, "tenant_code": tenant.code, "tenant_name": tenant.name, "source": "pamm_api"}


@router.post("/settlements")
def push_pamm_settlement(
    body: ConnectorPushIn,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
):
    """PAMM API 推送统一结算单（source=pamm_api）。

    与 MT5 connector 共用 _do_import，区别在于：
    - source 标记为 pamm_api（台账留痕区分数据来源）
    - 幂等键前缀 pamm:（同一租户的 MT5 和 PAMM 推送互不冲突）
    - 自动计算该周期佣金（同 MT5 connector）
    """
    tenant, cred = _tenant_and_cred(db, x_api_key)
    if rls_enabled():
        set_tenant_context(db, tenant.id)

    # PAMM 推送的 external_ref 如果没带，自动生成
    ext_ref = body.external_ref or f"pamm:{body.broker}:{body.master_account}:{body.period}"

    items = [
        SettlementItemIn(
            investor_account=it.investor_account,
            member_username=None,
            net_profit=it.net_profit,
            performance_fee=it.performance_fee,
            hwm_flag=it.hwm_flag,
        )
        for it in body.items
    ]
    adjustments: list[AdjustmentIn] = list(body.adjustments)
    try:
        out = _do_import(
            db,
            tenant.id,
            None,
            body.period,
            body.broker,
            body.master_account,
            "pamm_api",
            items,
            adjustments,
            external_ref=ext_ref,
        )
    except HTTPException:
        db.rollback()
        raise
    if not out.get("duplicate"):
        try:
            summary = compute_period(db, tenant.id, body.period, None)
            out["compute"] = {
                "pool_total": str(summary.pool_total),
                "grade_total": str(summary.grade_total),
                "matching_total": str(summary.matching_total),
                "leadership_total": str(summary.leadership_total),
                "payable_total": str(summary.payable_total),
                "residual_total": str(summary.residual_total),
            }
        except ValueError as exc:
            db.rollback()
            out["compute_error"] = str(exc)
    audit(
        db,
        tenant.id,
        None,
        "pamm.push",
        f"period={body.period} broker={body.broker} ref={ext_ref} duplicate={out.get('duplicate')}",
    )
    if not out.get("duplicate"):
        touch_pushed(db, cred, body.period)
    else:
        touch_seen(db, cred)
    db.commit()
    if not out.get("duplicate"):
        # 信号源业绩自动计算：流水入账成功后刷新匹配信号源（失败不影响推送结果）
        refresh_signal_stats_for_master(body.broker, body.master_account)
    return out
