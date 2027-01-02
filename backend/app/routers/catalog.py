"""平台接入目录：券商（brokers）与交易所（exchanges）。

- 读接口 `/catalog/brokers`、`/catalog/exchanges`：任何已登录用户（超管/团队长/推广员）可见，只返回启用项。
- 管理接口 `/platform/brokers`、`/platform/exchanges`：仅平台超管（get_admin_db 绕过 RLS，写审计日志）。
- 目录是平台级公共数据（不带 tenant_id）：全租户统一可见，符合「所有成员可见」的产品约定；
  数据库层 RLS 对 forex_app 角色只开放 SELECT（见 migrations/001_rls.sql）。
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_admin_db
from ..deps import audit, get_current_user, require_super_admin
from ..models import Broker, Exchange, SignalSource, User
from ..schemas import BrokerIn, BrokerPatch, ExchangeIn, ExchangePatch

router = APIRouter(tags=["catalog"])


def _broker_out(b: Broker) -> dict:
    return {
        "id": b.id,
        "name": b.name,
        "code": b.code,
        "logo_url": b.logo_url or "",
        "website": b.website or "",
        "access_modes": b.access_modes or [],
        "is_partner": bool(b.is_partner),
        "status": b.status,
        "description": b.description or "",
        "sort_order": b.sort_order,
        "created_at": b.created_at.isoformat() if b.created_at else None,
        "updated_at": b.updated_at.isoformat() if b.updated_at else None,
    }


def _exchange_out(e: Exchange) -> dict:
    return {
        "id": e.id,
        "name": e.name,
        "code": e.code,
        "logo_url": e.logo_url or "",
        "website": e.website or "",
        "payout_chains": e.payout_chains or [],
        "status": e.status,
        "description": e.description or "",
        "sort_order": e.sort_order,
        "created_at": e.created_at.isoformat() if e.created_at else None,
        "updated_at": e.updated_at.isoformat() if e.updated_at else None,
    }


# ============ 三端只读（已登录即可） ============


@router.get("/catalog/brokers")
def catalog_brokers(_user: User = Depends(get_current_user), db: Session = Depends(get_admin_db)):
    rows = db.scalars(
        select(Broker).where(Broker.status == "enabled").order_by(Broker.sort_order, Broker.id)
    ).all()
    return [_broker_out(b) for b in rows]


@router.get("/catalog/exchanges")
def catalog_exchanges(_user: User = Depends(get_current_user), db: Session = Depends(get_admin_db)):
    rows = db.scalars(
        select(Exchange).where(Exchange.status == "enabled").order_by(Exchange.sort_order, Exchange.id)
    ).all()
    return [_exchange_out(e) for e in rows]


# ============ 超管管理：券商 ============


@router.get("/platform/brokers")
def platform_brokers(_admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    rows = db.scalars(select(Broker).order_by(Broker.sort_order, Broker.id)).all()
    return [_broker_out(b) for b in rows]


@router.post("/platform/brokers")
def create_broker(body: BrokerIn, admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    if db.scalar(select(Broker.id).where(Broker.code == body.code)) is not None:
        raise HTTPException(status_code=409, detail="券商编码已存在")
    row = Broker(**body.model_dump())
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:  # 并发同名 code：唯一约束兜底
        db.rollback()
        raise HTTPException(status_code=409, detail="券商编码已存在") from exc
    audit(db, None, admin.id, "catalog.broker.create", f"code={row.code} name={row.name}")
    db.commit()
    db.refresh(row)
    return _broker_out(row)


@router.patch("/platform/brokers/{broker_id}")
def update_broker(
    broker_id: int,
    body: BrokerPatch,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    row = db.get(Broker, broker_id)
    if row is None:
        raise HTTPException(status_code=404, detail="券商不存在")
    data = body.model_dump(exclude_unset=True)
    if "code" in data and data["code"] != row.code:
        if db.scalar(select(Broker.id).where(Broker.code == data["code"], Broker.id != broker_id)) is not None:
            raise HTTPException(status_code=409, detail="券商编码已存在")
    for k, v in data.items():
        setattr(row, k, v)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="券商编码已存在") from exc
    changed = ",".join(sorted(data.keys()))
    audit(db, None, admin.id, "catalog.broker.update", f"id={broker_id} code={row.code} fields={changed}")
    db.commit()
    db.refresh(row)
    return _broker_out(row)


@router.delete("/platform/brokers/{broker_id}")
def delete_broker(broker_id: int, admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    row = db.get(Broker, broker_id)
    if row is None:
        raise HTTPException(status_code=404, detail="券商不存在")
    if db.scalar(select(SignalSource.id).where(SignalSource.broker_id == broker_id).limit(1)) is not None:
        raise HTTPException(status_code=409, detail="该券商下存在信号源，不能删除（可改为停用）")
    code, name = row.code, row.name
    db.delete(row)
    audit(db, None, admin.id, "catalog.broker.delete", f"id={broker_id} code={code} name={name}")
    db.commit()
    return {"deleted": broker_id}


# ============ 超管管理：交易所 ============


@router.get("/platform/exchanges")
def platform_exchanges(_admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)):
    rows = db.scalars(select(Exchange).order_by(Exchange.sort_order, Exchange.id)).all()
    return [_exchange_out(e) for e in rows]


@router.post("/platform/exchanges")
def create_exchange(
    body: ExchangeIn, admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)
):
    if db.scalar(select(Exchange.id).where(Exchange.code == body.code)) is not None:
        raise HTTPException(status_code=409, detail="交易所编码已存在")
    row = Exchange(**body.model_dump())
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="交易所编码已存在") from exc
    audit(db, None, admin.id, "catalog.exchange.create", f"code={row.code} name={row.name}")
    db.commit()
    db.refresh(row)
    return _exchange_out(row)


@router.patch("/platform/exchanges/{exchange_id}")
def update_exchange(
    exchange_id: int,
    body: ExchangePatch,
    admin: User = Depends(require_super_admin),
    db: Session = Depends(get_admin_db),
):
    row = db.get(Exchange, exchange_id)
    if row is None:
        raise HTTPException(status_code=404, detail="交易所不存在")
    data = body.model_dump(exclude_unset=True)
    if "code" in data and data["code"] != row.code:
        if db.scalar(select(Exchange.id).where(Exchange.code == data["code"], Exchange.id != exchange_id)) is not None:
            raise HTTPException(status_code=409, detail="交易所编码已存在")
    for k, v in data.items():
        setattr(row, k, v)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="交易所编码已存在") from exc
    changed = ",".join(sorted(data.keys()))
    audit(db, None, admin.id, "catalog.exchange.update", f"id={exchange_id} code={row.code} fields={changed}")
    db.commit()
    db.refresh(row)
    return _exchange_out(row)


@router.delete("/platform/exchanges/{exchange_id}")
def delete_exchange(
    exchange_id: int, admin: User = Depends(require_super_admin), db: Session = Depends(get_admin_db)
):
    row = db.get(Exchange, exchange_id)
    if row is None:
        raise HTTPException(status_code=404, detail="交易所不存在")
    code, name = row.code, row.name
    db.delete(row)
    audit(db, None, admin.id, "catalog.exchange.delete", f"id={exchange_id} code={code} name={name}")
    db.commit()
    return {"deleted": exchange_id}
