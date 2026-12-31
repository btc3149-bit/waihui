"""接入实例（步骤 5）测试：超管后台管理、API 凭证签发/轮换、connector 配置下发、健康状态跟踪、交易所配置只读视图、RLS 隔离。"""
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.database import SessionLocal, rls_enabled, set_tenant_context
from app.models import BrokerConnection

from .conftest import admin_headers, create_member, create_tenant, login

BROKER = {"name": "EC Markets", "code": "ecmarkets", "website": "https://www.ecmarkets.com", "access_modes": ["mt5", "csv"]}


def _conn_body(tenant_id, broker_id, master="M-100", **extra):
    return {
        "name": "EC Markets 主账户1",
        "kind": "mt5",
        "tenant_id": tenant_id,
        "broker_id": broker_id,
        "master_account": master,
        "mt5_server": "ECMarkets-Live",
        "fee_rate": "0.20",
        "comment_regex": r"(?i)(performance|profit\s*fee|pamm|业绩费)",
        "investor_login_regex": r"(\d{5,})",
        "deal_types": [2],
        "hwm_flag": True,
        "issue_key": True,
        **extra,
    }


def _setup(client):
    ha = admin_headers(client)
    b = client.post("/api/v1/platform/brokers", json=BROKER, headers=ha).json()
    t = create_tenant(client, ha, "conn-a", "conn_leader")
    hl = login(client, "conn_leader", "leader-pass1")
    m = create_member(client, hl, "conn_m1")
    r = client.post(
        "/api/v1/accounts",
        json={"member_node_id": m["node_id"], "broker": "EC Markets", "account_no": "880001", "master_account": "M-100"},
        headers=hl,
    )
    assert r.status_code == 200, r.text
    return ha, hl, b, t


def test_connection_lifecycle_config_push_and_rotation(client):
    ha, hl, b, t = _setup(client)
    # 未登录 / 团队长不可管理接入实例
    assert client.get("/api/v1/platform/connections").status_code == 401
    assert client.get("/api/v1/platform/connections", headers=hl).status_code == 403
    assert client.post("/api/v1/platform/connections", json=_conn_body(t["id"], b["id"]), headers=hl).status_code == 403

    # 创建实例并同时签发 API 凭证（明文只返回一次）
    r = client.post("/api/v1/platform/connections", json=_conn_body(t["id"], b["id"]), headers=ha)
    assert r.status_code == 200, r.text
    c = r.json()
    key = c["api_key"]
    assert key.startswith("fx_") and c["key_prefix"] == key[:10] and c["credential_id"]
    assert c["broker_name"] == "EC Markets" and c["tenant_code"] == "conn-a" and c["kind"] == "mt5"
    assert c["last_seen_at"] is None and c["last_push_at"] is None and c["enabled"] is True
    cid = c["id"]

    # 重复（租户 + 券商 + master）→ 409
    assert client.post("/api/v1/platform/connections", json=_conn_body(t["id"], b["id"]), headers=ha).status_code == 409
    # 参数校验
    assert client.post("/api/v1/platform/connections", json=_conn_body(t["id"], 99999, "M-X"), headers=ha).status_code == 400
    assert client.post("/api/v1/platform/connections", json=_conn_body(99999, b["id"], "M-X"), headers=ha).status_code == 400
    assert client.post("/api/v1/platform/connections", json=_conn_body(t["id"], b["id"], "M-X", kind="ftp"), headers=ha).status_code == 422
    assert client.post("/api/v1/platform/connections", json=_conn_body(t["id"], b["id"], "M-X", fee_rate="0"), headers=ha).status_code == 422
    assert client.post("/api/v1/platform/connections", json=_conn_body(t["id"], b["id"], "M-X", comment_regex="("), headers=ha).status_code == 422

    # connector whoami 可用并刷新 last_seen_at / 凭证 last_used_at
    r = client.get("/api/v1/connector/whoami", headers={"X-API-Key": key})
    assert r.status_code == 200, r.text
    assert r.json()["tenant_code"] == "conn-a"
    lst = client.get(f"/api/v1/platform/connections?tenant_id={t['id']}", headers=ha).json()
    assert lst[0]["last_seen_at"] is not None and lst[0]["credential_last_used_at"] is not None

    # connector 配置下发：券商/master/费率/正则等来自后台
    r = client.get("/api/v1/connector/config", headers={"X-API-Key": key})
    assert r.status_code == 200, r.text
    cfg = r.json()
    assert cfg["broker"] == "EC Markets" and cfg["broker_code"] == "ecmarkets"
    assert cfg["master_account"] == "M-100" and cfg["mt5_server"] == "ECMarkets-Live"
    assert Decimal(cfg["fee_rate"]) == Decimal("0.20")
    assert "performance" in cfg["comment_regex"] and cfg["deal_types"] == [2] and cfg["hwm_flag"] is True
    assert cfg["tenant_code"] == "conn-a" and cfg["instance_name"] == "EC Markets 主账户1"

    # connector 推送成功 → 记录 last_push_at / last_push_period
    r = client.post(
        "/api/v1/connector/settlements",
        json={
            "period": "2026-12",
            "broker": "EC Markets",
            "master_account": "M-100",
            "external_ref": "mt5:EC:conn-a:2026-12",
            "items": [{"investor_account": "880001", "net_profit": "1000", "performance_fee": "200"}],
        },
        headers={"X-API-Key": key},
    )
    assert r.status_code == 200, r.text
    lst = client.get("/api/v1/platform/connections", headers=ha).json()
    row = [x for x in lst if x["id"] == cid][0]
    assert row["last_push_at"] is not None and row["last_push_period"] == "2026-12"

    # 后台修改配置立即生效（fee_rate / comment_regex / name），不换 key
    r = client.patch(
        f"/api/v1/platform/connections/{cid}",
        json={"fee_rate": "0.25", "comment_regex": "(?i)业绩费", "name": "EC 主账户（改名）"},
        headers=ha,
    )
    assert r.status_code == 200, r.text
    cfg2 = client.get("/api/v1/connector/config", headers={"X-API-Key": key}).json()
    assert Decimal(cfg2["fee_rate"]) == Decimal("0.25") and cfg2["comment_regex"] == "(?i)业绩费"
    assert cfg2["instance_name"] == "EC 主账户（改名）"
    assert client.patch("/api/v1/platform/connections/99999", json={"name": "x"}, headers=ha).status_code == 404

    # 不签发凭证的实例（credential_id 为空）与冲突校验
    r2 = client.post("/api/v1/platform/connections", json=_conn_body(t["id"], b["id"], "M-200", issue_key=False), headers=ha)
    assert r2.status_code == 200
    c2 = r2.json()
    assert "api_key" not in c2 and c2["credential_id"] is None
    # PATCH 改成已被占用的 master → 409
    assert client.patch(f"/api/v1/platform/connections/{c2['id']}", json={"master_account": "M-100"}, headers=ha).status_code == 409

    # 轮换密钥：旧 Key 立即失效、新 Key 可用、健康状态清零重计
    r = client.post(f"/api/v1/platform/connections/{cid}/rotate-key", headers=ha)
    assert r.status_code == 200, r.text
    new_key = r.json()["key"]
    assert new_key != key and r.json()["key_prefix"] == new_key[:10]
    assert client.get("/api/v1/connector/whoami", headers={"X-API-Key": key}).status_code == 401
    assert client.get("/api/v1/connector/config", headers={"X-API-Key": new_key}).status_code == 200

    # 停用实例 → 配置下发 403；启用恢复
    assert client.patch(f"/api/v1/platform/connections/{cid}", json={"enabled": False}, headers=ha).status_code == 200
    assert client.get("/api/v1/connector/config", headers={"X-API-Key": new_key}).status_code == 403
    assert client.patch(f"/api/v1/platform/connections/{cid}", json={"enabled": True}, headers=ha).status_code == 200
    assert client.get("/api/v1/connector/config", headers={"X-API-Key": new_key}).status_code == 200

    # 删除实例 → 绑定凭证同时吊销
    r = client.delete(f"/api/v1/platform/connections/{cid}", headers=ha)
    assert r.status_code == 200 and r.json()["revoked_key_prefix"] == new_key[:10]
    assert client.get("/api/v1/connector/whoami", headers={"X-API-Key": new_key}).status_code == 401
    assert client.delete(f"/api/v1/platform/connections/{cid}", headers=ha).status_code == 404

    # 审计留痕
    acts = {x["action"] for x in client.get("/api/v1/platform/audit-logs?action=connection.", headers=ha).json()}
    assert {"connection.create", "connection.update", "connection.rotate_key", "connection.delete"} <= acts


def test_unbound_credential_pamm_instance_and_exchange_oversight(client):
    ha, hl, b, t = _setup(client)
    # 未绑定实例的普通租户 API 凭证：whoami 正常，config 404
    r = client.post(f"/api/v1/tenants/{t['id']}/api-credentials", headers=ha)
    assert r.status_code == 200
    plain = r.json()["key"]
    assert client.get("/api/v1/connector/whoami", headers={"X-API-Key": plain}).status_code == 200
    r = client.get("/api/v1/connector/config", headers={"X-API-Key": plain})
    assert r.status_code == 404 and "未绑定接入实例" in r.json()["detail"]
    assert client.get("/api/v1/connector/config", headers={"X-API-Key": "fx_bad"}).status_code == 401
    assert client.get("/api/v1/connector/config").status_code == 401

    # PAMM API 接入实例：pamm whoami / push 也能刷新健康状态
    r = client.post(
        "/api/v1/platform/connections",
        json=_conn_body(t["id"], b["id"], "M-PAMM", kind="pamm_api", issue_key=True),
        headers=ha,
    )
    assert r.status_code == 200, r.text
    pk = r.json()["api_key"]
    pamm_id = r.json()["id"]
    r = client.get("/api/v1/pamm/whoami", headers={"X-API-Key": pk})
    assert r.status_code == 200 and r.json()["source"] == "pamm_api"
    seen = [x for x in client.get("/api/v1/platform/connections", headers=ha).json() if x["id"] == pamm_id][0]
    assert seen["last_seen_at"] is not None and seen["last_push_at"] is None
    r = client.post(
        "/api/v1/pamm/settlements",
        json={
            "period": "2026-12",
            "broker": "EC Markets",
            "master_account": "M-PAMM",
            "items": [{"investor_account": "880001", "net_profit": "500", "performance_fee": "100"}],
        },
        headers={"X-API-Key": pk},
    )
    assert r.status_code == 200, r.text
    pushed = [x for x in client.get("/api/v1/platform/connections", headers=ha).json() if x["id"] == pamm_id][0]
    assert pushed["last_push_at"] is not None and pushed["last_push_period"] == "2026-12"

    # 交易所配置只读视图（超管）：只看掩码，不泄露密钥；团队长 403
    r = client.put(
        "/api/v1/payouts/exchange-config",
        json={"exchange": "binance", "api_key": "abcd1234efgh5678", "api_secret": "super-secret-xyz", "network": "TRC20", "enabled": True},
        headers=hl,
    )
    assert r.status_code == 200, r.text
    assert client.get("/api/v1/platform/exchange-configs", headers=hl).status_code == 403
    rows = client.get("/api/v1/platform/exchange-configs", headers=ha).json()
    assert len(rows) == 1
    row = rows[0]
    assert row["tenant_code"] == "conn-a" and row["exchange"] == "binance" and row["network"] == "TRC20" and row["enabled"] is True
    assert "abcd1234efgh5678" not in row["api_key_masked"] and "super-secret-xyz" not in str(row)
    assert row["updated_at"] is not None


def test_connection_rls_isolation(client):
    ha, _hl, b, t = _setup(client)
    r = client.post("/api/v1/platform/connections", json=_conn_body(t["id"], b["id"], "M-100", issue_key=False), headers=ha)
    assert r.status_code == 200
    t2 = create_tenant(client, ha, "conn-b", "conn_leader_b")
    if not rls_enabled():
        pytest.skip("RLS 未启用")
    db = SessionLocal()
    try:
        # 无租户上下文（超管 NULL 路径）：看不到带 tenant_id 的接入实例
        assert db.scalars(select(BrokerConnection)).all() == []
        # 租户 A 上下文：只看得到 A 自己的实例
        set_tenant_context(db, t["id"])
        rows = db.scalars(select(BrokerConnection)).all()
        assert [x.tenant_id for x in rows] == [t["id"]]
        db.rollback()
        # 租户 B 上下文：看不到 A 的实例
        set_tenant_context(db, t2["id"])
        assert db.scalars(select(BrokerConnection)).all() == []
        db.rollback()
    finally:
        db.close()
