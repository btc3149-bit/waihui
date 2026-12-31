"""接入实例管理（步骤 5）：超管后台登记每一路真实对接（券商 MT5 只读 connector / PAMM API）。

- 创建实例时可同时签发绑定该实例的 API 凭证（明文只返回一次）；支持轮换密钥（旧凭证立即吊销）
- connector 只持 API Key + 终端路径，券商/master/费率/正则等通过 GET /api/v1/connector/config 拉取
- 健康状态：last_seen_at（最近连接）/ last_push_at + last_push_period（最近成功推送），由 connector 入口刷新
- 另提供 GET /platform/exchange-configs：超管只读查看各租户的交易所提币配置（API Key 掩码，不返回密钥）
"""
import hashlib
import secrets

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_admin_db
from ..deps import audit, require_super_admin
from ..models import (
    Broker,
    BrokerConnection,
    Tenant,
    TenantApiCredential,
    TenantExchangeConfig,
    User,
    utcnow,
)
from ..payouts.crypto import SecretBoxError, decrypt_secret, mask
from ..schemas import ConnectionIn, ConnectionPatch

router = APIRouter(tags=["connections"])


def conn_out(c: BrokerConnection, tenant: Tenant | None = None, broker: Broker | None = None,
             cred: TenantApiCredential | None = None) -> dict:
    return {
        "id": c.id,
        "name": c.name,
        "kind": c.kind,
        "tenant_id": c.tenant_id,
        "tenant_code": tenant.code if tenant else None,
        "tenant_name": tenant.name if tenant else None,
        "broker_id": c.broker_id,
        "broker_name": broker.name if broker else None,
        "broker_code": broker.code if broker else None,
        "master_account": c.master_account or "",
        "mt5_server": c.mt5_server or "",
        "fee_rate": str(c.fee_rate),
        "comment_regex": c.comment_regex or "",
        "investor_login_regex": c.investor_login_regex or "",
        "deal_types": c.deal_types or [],
        "hwm_flag": bool(c.hwm_flag),
        "note": c.note or "",
        "enabled": bool(c.enabled),
        "credential_id": c.credential_id,
        "key_prefix": cred.key_prefix if cred is not None else None,
        "credential_status": cred.status if cred is not None else None,
        "credential_last_used_at": cred.last_used_at.isoformat() if cred is not None and cred.last_used_at else None,
        "last_seen_at": c.last_seen_at.isoformat() if c.last_seen_at else None,
        "last_push_at": c.last_push_at.isoformat() if c.last_push_at else None,
        "last_push_period": c.last_push_period or "",
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


def _refs(db: Session, rows: list[BrokerConnection]):
    tids = {c.tenant_id for c in rows}
    bids = {c.broker_id for c in rows}
    cids = {c.credential_id for c in rows if c.credential_id is not None}
    tenants = {t.id: t for t in db.scalars(select(Tenant).where(Tenant.id.in_(tids))).all()} if tids else {}
    brokers = {b.id: b for b in db.scalars(select(Broker).where(Broker.id.in_(bids))).all()} if bids else {}
    creds = (
        {x.id: x for x in db.scalars(select(TenantApiCredential).where(TenantApiCredential.id.in_(cids))).all()}
        if cids
        else {}
    )
    return tenants, brokers, creds


def _one_out(db: Session, c: BrokerConnection) -> dict:
    t, b, k = _refs(db, [c])
    return conn_out(c, t.get(c.tenant_id), b.get(c.broker_id), k.get(c.credential_id) if c.credential_id else None)


def _issue_credential(db: Session, tenant_id: int) -> tuple[str, TenantApiCredential]:
    key = "fx_" + secrets.token_urlsafe(24)
    cred = TenantApiCredential(
        tenant_id=tenant_id,
        key_prefix=key[:10],
        key_hash=hashlib.sha256(key.encode("utf-8")).hexdigest(),
    )
    db.add(cred)
    db.flush()
    return key, cred


def _check_dup(db: Session, tenant_id: int, broker_id: int, master_account: str, exclude_id: int | None = None) -> None:
    stmt = select(BrokerConnection.id).where(
        BrokerConnection.tenant_id == tenant_id,
        BrokerConnection.broker_id == broker_id,
        BrokerConnection.master_account == master_account,
    )
    if exclude_id is not None:
        stmt = stmt.where(BrokerConnection.id != exclude_id)
    if db.scalar(stmt.limit(1)) is not None:
        raise HTTPException(status_code=409, detail="该租户在此券商下的 master 账户已存在接入实例")


@router.get("/platform/connections")
def list_connections(
    tenant_id: int | None = None,
    broker_id: int | None = None,
    kind: str | None = None,
    enabled: bool | None = None,
    _admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    stmt = select(BrokerConnection).order_by(BrokerConnection.id.desc())
    if tenant_id is not None:
        stmt = stmt.where(BrokerConnection.tenant_id == tenant_id)
    if broker_id is not None:
        stmt = stmt.where(BrokerConnection.broker_id == broker_id)
    if kind in ("mt5", "pamm_api"):
        stmt = stmt.where(BrokerConnection.kind == kind)
    if enabled is not None:
        stmt = stmt.where(BrokerConnection.enabled == enabled)
    rows = db.scalars(stmt).all()
    tenants, brokers, creds = _refs(db, rows)
    return [conn_out(c, tenants.get(c.tenant_id), brokers.get(c.broker_id), creds.get(c.credential_id) if c.credential_id else None) for c in rows]


@router.post("/platform/connections")
def create_connection(body: ConnectionIn, admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    broker = db.get(Broker, body.broker_id)
    if broker is None:
        raise HTTPException(status_code=400, detail="所属券商不存在")
    tenant = db.get(Tenant, body.tenant_id)
    if tenant is None:
        raise HTTPException(status_code=400, detail="租户不存在")
    _check_dup(db, body.tenant_id, body.broker_id, body.master_account)
    data = body.model_dump(exclude={"issue_key"})
    row = BrokerConnection(**data)
    api_key = None
    cred = None
    if body.issue_key:
        api_key, cred = _issue_credential(db, body.tenant_id)
        row.credential_id = cred.id
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="接入实例冲突（租户 + 券商 + master 账户重复）") from exc
    audit(
        db, None, admin.id, "connection.create",
        f"id={row.id} name={row.name} kind={row.kind} tenant={body.tenant_id} broker={body.broker_id} master={row.master_account} key_prefix={cred.key_prefix if cred else '-'}",
    )
    db.commit()
    db.refresh(row)
    out = conn_out(row, tenant, broker, cred)
    if api_key:
        out["api_key"] = api_key
        out["note_key"] = "API Key 明文只显示这一次，请立即保存"
    return out


@router.patch("/platform/connections/{conn_id}")
def update_connection(
    conn_id: int,
    body: ConnectionPatch,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    row = db.get(BrokerConnection, conn_id)
    if row is None:
        raise HTTPException(status_code=404, detail="接入实例不存在")
    data = body.model_dump(exclude_unset=True)
    if "tenant_id" in data and db.get(Tenant, data["tenant_id"]) is None:
        raise HTTPException(status_code=400, detail="租户不存在")
    if "broker_id" in data and db.get(Broker, data["broker_id"]) is None:
        raise HTTPException(status_code=400, detail="所属券商不存在")
    merged_tenant = data.get("tenant_id", row.tenant_id)
    merged_broker = data.get("broker_id", row.broker_id)
    merged_master = data.get("master_account", row.master_account)
    _check_dup(db, merged_tenant, merged_broker, merged_master, exclude_id=conn_id)
    for k, v in data.items():
        setattr(row, k, v)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="接入实例冲突（租户 + 券商 + master 账户重复）") from exc
    audit(db, None, admin.id, "connection.update", f"id={conn_id} fields={','.join(sorted(data.keys()))}")
    db.commit()
    db.refresh(row)
    return _one_out(db, row)


@router.delete("/platform/connections/{conn_id}")
def delete_connection(conn_id: int, admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    row = db.get(BrokerConnection, conn_id)
    if row is None:
        raise HTTPException(status_code=404, detail="接入实例不存在")
    prefix = "-"
    if row.credential_id is not None:
        cred = db.get(TenantApiCredential, row.credential_id)
        if cred is not None:
            prefix = cred.key_prefix
            if cred.status == "active":
                cred.status = "revoked"
                cred.revoked_at = utcnow()
    name = row.name
    db.delete(row)
    audit(db, None, admin.id, "connection.delete", f"id={conn_id} name={name} revoked_key={prefix}")
    db.commit()
    return {"deleted": conn_id, "revoked_key_prefix": prefix if prefix != "-" else None}


@router.post("/platform/connections/{conn_id}/rotate-key")
def rotate_connection_key(conn_id: int, admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    """轮换接入实例的 API Key：签发新凭证并立即吊销旧凭证（明文只返回一次）。"""
    row = db.get(BrokerConnection, conn_id)
    if row is None:
        raise HTTPException(status_code=404, detail="接入实例不存在")
    old_prefix = "-"
    if row.credential_id is not None:
        old = db.get(TenantApiCredential, row.credential_id)
        if old is not None:
            old_prefix = old.key_prefix
            if old.status == "active":
                old.status = "revoked"
                old.revoked_at = utcnow()
    api_key, cred = _issue_credential(db, row.tenant_id)
    row.credential_id = cred.id
    row.last_seen_at = None
    row.last_push_at = None
    row.last_push_period = ""
    audit(db, None, admin.id, "connection.rotate_key", f"id={conn_id} old_prefix={old_prefix} new_prefix={cred.key_prefix}")
    db.commit()
    return {
        "id": row.id,
        "credential_id": cred.id,
        "key": api_key,
        "key_prefix": cred.key_prefix,
        "note": "新 API Key 明文只显示这一次；旧 Key 已立即吊销",
    }


@router.get("/platform/exchange-configs")
def list_exchange_configs(_admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    """超管只读查看各租户的交易所提币配置（只返回掩码，不返回密钥）。"""
    tenants = {t.id: t for t in db.scalars(select(Tenant)).all()}
    out = []
    for cfg in db.scalars(select(TenantExchangeConfig).order_by(TenantExchangeConfig.id)).all():
        try:
            key_masked = mask(decrypt_secret(cfg.api_key_enc)) if cfg.api_key_enc else "（未配置）"
        except SecretBoxError:
            key_masked = "（无法解密）"
        t = tenants.get(cfg.tenant_id)
        out.append(
            {
                "id": cfg.id,
                "tenant_id": cfg.tenant_id,
                "tenant_code": t.code if t else None,
                "tenant_name": t.name if t else None,
                "exchange": cfg.exchange,
                "network": cfg.network,
                "api_key_masked": key_masked,
                "enabled": bool(cfg.enabled),
                "updated_at": cfg.updated_at.isoformat() if cfg.updated_at else None,
            }
        )
    return out
