"""connector 推送入口（模块 4 的 MT5 只读 connector 侧）。

鉴权：平台签发的租户 API 凭证（X-API-Key），可随时吊销；只走 HTTPS 推模式，不需要入站端口。
幂等：同一租户同一 external_ref 只入账一次，重复推送返回已存在的结算单。

RLS：凭证查询用超管引擎（tenant_api_credentials 不启用 RLS），
业务处理用应用引擎并 SET LOCAL app.tenant_id。
"""
import hashlib

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db, rls_enabled, set_tenant_context
from ..deps import audit
from ..engine.commission import compute_period
from ..models import Tenant, TenantApiCredential
from ..schemas import AdjustmentIn, ConnectorPushIn, SettlementItemIn
from ..engine.signal_stats import refresh_signal_stats_for_master
from .settlements import _do_import

router = APIRouter(prefix="/connector", tags=["connector"])


def _tenant_by_api_key(db: Session, api_key: str | None) -> Tenant:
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
    return tenant


@router.get("/whoami")
def whoami(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
):
    """connector 连通性自检：确认 API 凭证有效、租户启用。"""
    tenant = _tenant_by_api_key(db, x_api_key)
    return {"tenant_id": tenant.id, "tenant_code": tenant.code, "tenant_name": tenant.name, "status": tenant.status}


@router.post("/settlements")
def push_settlement(
    body: ConnectorPushIn,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
):
    """MT5 只读 connector 推送统一结算单（source=mt5）。

    明细只带 investor 账户号；归属成员按租户已挂载的 (broker, account_no) 解析，
    未挂载的账户整单拒绝（400），避免资金挂错人。
    """
    tenant = _tenant_by_api_key(db, x_api_key)
    # 同一会话上设租户上下文（tenant_api_credentials 不启用 RLS，查凭证不受影响）
    if rls_enabled():
        set_tenant_context(db, tenant.id)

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
            "mt5",
            items,
            adjustments,
            external_ref=body.external_ref,
        )
    except HTTPException:
        db.rollback()
        raise
    # 月结全自动：推送入账成功后立即按最新数据计算该周期（重复推送不重算；失败不影响推送结果）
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
        "connector.push",
        f"period={body.period} broker={body.broker} ref={body.external_ref} duplicate={out.get('duplicate')}",
    )
    db.commit()
    if not out.get("duplicate"):
        # 信号源业绩自动计算：流水入账成功后刷新匹配信号源（失败不影响推送结果）
        refresh_signal_stats_for_master(body.broker, body.master_account)
    return out
