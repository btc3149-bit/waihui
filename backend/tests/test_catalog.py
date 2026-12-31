"""平台接入目录（券商 / 交易所）测试：超管维护、三端可见、启停隐藏、审计、校验、RLS 只读。"""
import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.database import SessionLocal, rls_enabled
from app.models import Broker

from .conftest import admin_headers, create_member, create_tenant, login

BROKER = {
    "name": "EC Markets",
    "code": "ECMarkets",
    "logo_url": "https://example.com/ec.png",
    "website": "https://www.ecmarkets.com",
    "access_modes": ["mt5", "csv"],
    "description": "MT5 只读账户接入",
    "sort_order": 10,
}
EXCHANGE = {
    "name": "Binance 币安",
    "code": "binance",
    "website": "https://www.binance.com",
    "payout_chains": ["TRC20", "ERC20", "BEP20"],
    "description": "交易所提币 API",
    "sort_order": 10,
}


def test_catalog_admin_crud_and_all_roles_visible(client):
    ha = admin_headers(client)
    # 未登录不可读
    assert client.get("/api/v1/catalog/brokers").status_code == 401
    assert client.get("/api/v1/catalog/exchanges").status_code == 401

    # 超管新增（code 自动转小写）
    r = client.post("/api/v1/platform/brokers", json=BROKER, headers=ha)
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["code"] == "ecmarkets" and b["access_modes"] == ["mt5", "csv"] and b["status"] == "enabled"
    r = client.post("/api/v1/platform/exchanges", json=EXCHANGE, headers=ha)
    assert r.status_code == 200, r.text
    e = r.json()
    assert e["payout_chains"] == ["TRC20", "ERC20", "BEP20"]

    # 建租户 + 推广员
    create_tenant(client, ha, "cat-a", "cat_leader")
    hl = login(client, "cat_leader", "leader-pass1")
    create_member(client, hl, "cat_m1")
    hm = login(client, "cat_m1", "member-pass1")

    # 团队长/推广员都能看到已对接目录
    for h in (hl, hm):
        assert [x["code"] for x in client.get("/api/v1/catalog/brokers", headers=h).json()] == ["ecmarkets"]
        assert [x["code"] for x in client.get("/api/v1/catalog/exchanges", headers=h).json()] == ["binance"]
        # 但管理接口一律 403
        assert client.get("/api/v1/platform/brokers", headers=h).status_code == 403
        assert client.get("/api/v1/platform/exchanges", headers=h).status_code == 403
        assert client.post("/api/v1/platform/brokers", json={**BROKER, "code": "hack1"}, headers=h).status_code == 403
        assert client.patch(f"/api/v1/platform/brokers/{b['id']}", json={"status": "disabled"}, headers=h).status_code == 403
        assert client.delete(f"/api/v1/platform/brokers/{b['id']}", headers=h).status_code == 403
        assert client.post("/api/v1/platform/exchanges", json={**EXCHANGE, "code": "hack2"}, headers=h).status_code == 403

    # 停用 → 三端目录隐藏，超管列表仍可见
    r = client.patch(f"/api/v1/platform/brokers/{b['id']}", json={"status": "disabled"}, headers=ha)
    assert r.status_code == 200 and r.json()["status"] == "disabled"
    assert client.get("/api/v1/catalog/brokers", headers=hm).json() == []
    assert [x["code"] for x in client.get("/api/v1/platform/brokers", headers=ha).json()] == ["ecmarkets"]
    # 再次启用
    r = client.patch(f"/api/v1/platform/brokers/{b['id']}", json={"status": "enabled", "name": "EC Markets 安盈"}, headers=ha)
    assert r.status_code == 200 and r.json()["name"] == "EC Markets 安盈"
    assert len(client.get("/api/v1/catalog/brokers", headers=hm).json()) == 1

    # 审计日志留痕
    logs = client.get("/api/v1/platform/audit-logs?action=catalog.broker", headers=ha).json()
    assert {"catalog.broker.create", "catalog.broker.update"} <= {x["action"] for x in logs}
    assert any("fields=name,status" in x["detail"] for x in logs)

    # 删除交易所
    assert client.delete(f"/api/v1/platform/exchanges/{e['id']}", headers=ha).status_code == 200
    assert client.delete(f"/api/v1/platform/exchanges/{e['id']}", headers=ha).status_code == 404
    assert client.get("/api/v1/catalog/exchanges", headers=hm).json() == []
    logs = client.get("/api/v1/platform/audit-logs?action=catalog.exchange", headers=ha).json()
    assert {"catalog.exchange.create", "catalog.exchange.delete"} <= {x["action"] for x in logs}


def test_catalog_validation_and_conflicts(client):
    ha = admin_headers(client)
    assert client.post("/api/v1/platform/brokers", json=BROKER, headers=ha).status_code == 200
    # 编码重复（大小写归一后）→ 409
    r = client.post("/api/v1/platform/brokers", json={**BROKER, "name": "另一个"}, headers=ha)
    assert r.status_code == 409
    # 对接方式非法 / 官网非法 / 编码非法
    assert client.post("/api/v1/platform/brokers", json={**BROKER, "code": "ok1", "access_modes": ["ftp"]}, headers=ha).status_code == 422
    assert client.post("/api/v1/platform/brokers", json={**BROKER, "code": "ok2", "website": "javascript:alert(1)"}, headers=ha).status_code == 422
    assert client.post("/api/v1/platform/brokers", json={**BROKER, "code": "Bad Code"}, headers=ha).status_code == 422
    # 交易所：链非法 422；编码重复 409
    assert client.post("/api/v1/platform/exchanges", json=EXCHANGE, headers=ha).status_code == 200
    assert client.post("/api/v1/platform/exchanges", json={**EXCHANGE, "name": "x"}, headers=ha).status_code == 409
    assert client.post("/api/v1/platform/exchanges", json={**EXCHANGE, "code": "okx", "payout_chains": ["BTC"]}, headers=ha).status_code == 422
    # PATCH 改 code 撞已有 → 409；改不存在 → 404
    e2 = client.post("/api/v1/platform/exchanges", json={**EXCHANGE, "code": "okx", "name": "OKX"}, headers=ha).json()
    r = client.patch(f"/api/v1/platform/exchanges/{e2['id']}", json={"code": "binance"}, headers=ha)
    assert r.status_code == 409
    assert client.patch("/api/v1/platform/exchanges/99999", json={"name": "x"}, headers=ha).status_code == 404
    assert client.patch("/api/v1/platform/brokers/99999", json={"name": "x"}, headers=ha).status_code == 404
    assert client.delete("/api/v1/platform/brokers/99999", headers=ha).status_code == 404


def test_catalog_tables_rls_readonly_for_app_role(client):
    """平台目录在数据库层对应用角色只读：无租户上下文也能 SELECT，但 INSERT 被 RLS 拒绝。"""
    ha = admin_headers(client)
    r = client.post("/api/v1/platform/brokers", json={**BROKER, "code": "rls-broker"}, headers=ha)
    assert r.status_code == 200
    if not rls_enabled():
        pytest.skip("RLS 未启用")
    db = SessionLocal()
    try:
        rows = db.scalars(select(Broker)).all()
        assert [b.code for b in rows] == ["rls-broker"]
        db.add(Broker(name="越权写入", code="hacked", access_modes=[], status="enabled", logo_url="", website="", description=""))
        with pytest.raises(SQLAlchemyError):
            db.commit()
        db.rollback()
    finally:
        db.close()
