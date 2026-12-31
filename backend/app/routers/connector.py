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
from ..engine.connections import bound_connection, touch_pushed, touch_seen
from ..models import Broker, Tenant, TenantApiCredential
from ..schemas import AdjustmentIn, ConnectorPushIn, SettlementItemIn
from ..engine.signal_stats import refresh_signal_stats_for_master
from .settlements import _do_import

router = APIRouter(prefix="/connector", tags=["connector"])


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
    """connector 连通性自检：确认 API 凭证有效、租户启用；同时刷新凭证/接入实例最近连接时间。"""
    tenant, cred = _tenant_and_cred(db, x_api_key)
    if rls_enabled():
        set_tenant_context(db, tenant.id)
    touch_seen(db, cred)
    db.commit()
    return {"tenant_id": tenant.id, "tenant_code": tenant.code, "tenant_name": tenant.name, "status": tenant.status}


@router.get("/config")
def connector_config(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    db: Session = Depends(get_db),
):
    """接入实例配置下发（步骤 5）：connector 只需 API Key + 本地终端路径，券商/master/费率/正则等从这里拉取。

    后台「接入管理 → 接入实例」改完即生效；凭证未绑定实例返回 404，实例停用返回 403。
    """
    tenant, cred = _tenant_and_cred(db, x_api_key)
    if rls_enabled():
        set_tenant_context(db, tenant.id)
    touch_seen(db, cred)
    db.commit()
    conn = bound_connection(db, cred.id)
    if conn is None:
        raise HTTPException(status_code=404, detail="该 API 凭证未绑定接入实例（请在后台「接入管理」创建并绑定）")
    if not conn.enabled:
        raise HTTPException(status_code=403, detail="接入实例已停用，请联系平台管理员")
    broker = db.get(Broker, conn.broker_id)
    return {
        "instance_id": conn.id,
        "instance_name": conn.name,
        "kind": conn.kind,
        "tenant_id": tenant.id,
        "tenant_code": tenant.code,
        "broker": broker.name if broker else "",
        "broker_code": broker.code if broker else "",
        "master_account": conn.master_account or "",
        "mt5_server": conn.mt5_server or "",
        "fee_rate": str(conn.fee_rate),
        "comment_regex": conn.comment_regex or "",
        "investor_login_regex": conn.investor_login_regex or "",
        "deal_types": conn.deal_types or [],
        "hwm_flag": bool(conn.hwm_flag),
    }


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
    tenant, cred = _tenant_and_cred(db, x_api_key)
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
    if not out.get("duplicate"):
        touch_pushed(db, cred, body.period)
    else:
        touch_seen(db, cred)
    db.commit()
    if not out.get("duplicate"):
        # 信号源业绩自动计算：流水入账成功后刷新匹配信号源（失败不影响推送结果）
        refresh_signal_stats_for_master(body.broker, body.master_account)
    return out
