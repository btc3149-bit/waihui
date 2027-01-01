"""信号源（步骤 2）测试：超管上架/编辑/下架、三端可见性、PAMM 链接要求、筛选、审计与 RLS 只读。"""
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.database import SessionLocal, rls_enabled
from app.models import SignalSource

from .conftest import ack_disclosure, admin_headers, create_member, create_tenant, login

BROKER = {"name": "山海证券 ZFX", "code": "zfx", "website": "https://www.zfx.com", "access_modes": ["mt5", "csv"]}
BASE_SIGNAL = {
    "code": "alpha-1",
    "name": "山海稳健 1 号",
    "status": "draft",
    "master_account": "M-20001",
    "logo_url": "",
    "provider": "platform",
    "provider_name": "平台自营",
    "strategy_type": "趋势",
    "symbols": ["XAUUSD", "EURUSD"],
    "risk_level": "medium",
    "start_date": "2026-01-01",
    "min_follow_amount": "500",
    "fee_note": "盈利分成按券商 PAMM 协议",
    "summary": "低回撤趋势策略",
    "description": "详细介绍",
    "tags": ["稳健", "黄金"],
    "sort_order": 10,
}


def _setup(client):
    ha = admin_headers(client)
    b = client.post("/api/v1/platform/brokers", json=BROKER, headers=ha).json()
    create_tenant(client, ha, "sig-a", "sig_leader")
    hl = login(client, "sig_leader", "leader-pass1")
    create_member(client, hl, "sig_m1")
    hm = login(client, "sig_m1", "member-pass1")
    ack_disclosure(client, hl)
    ack_disclosure(client, hm)
    return ha, hl, hm, b


def test_signal_lifecycle_visibility_and_pamm_jump(client):
    ha, hl, hm, b = _setup(client)
    # 未登录不可读
    assert client.get("/api/v1/catalog/signals").status_code == 401

    # 超管建草稿（无券商/无 PAMM 链接也允许，草稿仅后台可见）
    r = client.post("/api/v1/platform/signals", json={**BASE_SIGNAL, "status": "draft"}, headers=ha)
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["stats_source"] == "none" and s["has_stats"] is False

    # 草稿对团队长/会员不可见，详情 404
    for h in (hl, hm):
        assert client.get("/api/v1/catalog/signals", headers=h).json() == []
        assert client.get(f"/api/v1/catalog/signals/{s['id']}", headers=h).status_code == 404
        # 管理接口一律 403
        assert client.get("/api/v1/platform/signals", headers=h).status_code == 403
        assert client.post("/api/v1/platform/signals", json={**BASE_SIGNAL, "code": "hack"}, headers=h).status_code == 403
        assert client.patch(f"/api/v1/platform/signals/{s['id']}", json={"status": "running"}, headers=h).status_code == 403
        assert client.delete(f"/api/v1/platform/signals/{s['id']}", headers=h).status_code == 403

    # 草稿未绑定券商直接上架 → 400
    r = client.patch(f"/api/v1/platform/signals/{s['id']}", json={"status": "running"}, headers=ha)
    assert r.status_code == 400, r.text
    # 绑券商但无 PAMM 链接 → 400
    r = client.patch(f"/api/v1/platform/signals/{s['id']}", json={"broker_id": b["id"]}, headers=ha)
    assert r.status_code == 200
    r = client.patch(f"/api/v1/platform/signals/{s['id']}", json={"status": "running"}, headers=ha)
    assert r.status_code == 400 and "PAMM" in r.json()["detail"]

    # 填 PAMM 链接并上架（运行中）
    pamm = "https://pamm.zfx.com/share/alpha1"
    r = client.patch(
        f"/api/v1/platform/signals/{s['id']}",
        json={"status": "running", "pamm_url": pamm},
        headers=ha,
    )
    assert r.status_code == 200, r.text
    up = r.json()
    assert up["status"] == "running" and up["pamm_url"] == pamm
    assert up["broker"]["code"] == "zfx" and up["broker"]["name"] == "山海证券 ZFX"

    # 上架后团队长/会员都能看到列表与详情，并拿到 PAMM 跳转链接
    for h in (hl, hm):
        lst = client.get("/api/v1/catalog/signals", headers=h).json()
        assert [x["code"] for x in lst] == ["alpha-1"]
        assert lst[0]["pamm_url"] == pamm and lst[0]["broker"]["code"] == "zfx"
        d = client.get(f"/api/v1/catalog/signals/{s['id']}", headers=h)
        assert d.status_code == 200 and d.json()["name"] == "山海稳健 1 号"

    # 筛选：broker_id / risk_level / q / status
    assert len(client.get(f"/api/v1/catalog/signals?broker_id={b['id']}", headers=hm).json()) == 1
    assert client.get("/api/v1/catalog/signals?broker_id=99999", headers=hm).json() == []
    assert len(client.get("/api/v1/catalog/signals?risk_level=medium", headers=hm).json()) == 1
    assert client.get("/api/v1/catalog/signals?risk_level=high", headers=hm).json() == []
    assert len(client.get("/api/v1/catalog/signals?q=稳健", headers=hm).json()) == 1
    assert client.get("/api/v1/catalog/signals?q=不存在", headers=hm).json() == []
    assert len(client.get("/api/v1/catalog/signals?status=paused", headers=hm).json()) == 0

    # 人工录入业绩 → stats_source=manual, has_stats=true；清空 → none
    r = client.patch(
        f"/api/v1/platform/signals/{s['id']}",
        json={"stat_return_total": "12.5", "stat_max_drawdown": "3.2", "stat_win_rate": "61", "stat_running_days": 180, "stat_followers": 12, "stat_aum": "120000"},
        headers=ha,
    )
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["stats_source"] == "manual" and j["has_stats"] is True
    assert Decimal(j["stats"]["return_total"]) == Decimal("12.5") and j["stats"]["running_days"] == 180
    r = client.patch(f"/api/v1/platform/signals/{s['id']}", json={"stat_return_total": None, "stat_max_drawdown": None, "stat_win_rate": None, "stat_running_days": None, "stat_followers": None, "stat_aum": None}, headers=ha)
    assert r.status_code == 200 and r.json()["stats_source"] == "none"

    # 下线（offline）→ 三端隐藏；恢复上架（raising）→ 又可见
    r = client.patch(f"/api/v1/platform/signals/{s['id']}", json={"status": "offline"}, headers=ha)
    assert r.status_code == 200
    assert client.get("/api/v1/catalog/signals", headers=hm).json() == []
    assert client.get(f"/api/v1/catalog/signals/{s['id']}", headers=hm).status_code == 404
    assert [x["code"] for x in client.get("/api/v1/platform/signals", headers=ha).json()] == ["alpha-1"]
    r = client.patch(f"/api/v1/platform/signals/{s['id']}", json={"status": "raising"}, headers=ha)
    assert r.status_code == 200 and len(client.get("/api/v1/catalog/signals", headers=hm).json()) == 1

    # 审计日志留痕
    logs = client.get("/api/v1/platform/audit-logs?action=signal.", headers=ha).json()
    actions = {x["action"] for x in logs}
    assert {"signal.create", "signal.update"} <= actions

    # 券商下有信号源时禁止删除券商（可停用）
    assert client.delete(f"/api/v1/platform/brokers/{b['id']}", headers=ha).status_code == 409

    # 删除信号源后可删券商
    assert client.delete(f"/api/v1/platform/signals/{s['id']}", headers=ha).status_code == 200
    assert client.delete(f"/api/v1/platform/signals/{s['id']}", headers=ha).status_code == 404
    assert client.get("/api/v1/catalog/signals", headers=hm).json() == []
    assert "signal.delete" in {x["action"] for x in client.get("/api/v1/platform/audit-logs?action=signal.", headers=ha).json()}
    assert client.delete(f"/api/v1/platform/brokers/{b['id']}", headers=ha).status_code == 200


def test_signal_validation_and_conflicts(client):
    ha, _hl, _hm, b = _setup(client)
    ok = {**BASE_SIGNAL, "broker_id": b["id"], "pamm_url": "https://pamm.example.com/s/1", "status": "raising"}
    r = client.post("/api/v1/platform/signals", json=ok, headers=ha)
    assert r.status_code == 200, r.text
    # 编号重复（归一化后）→ 409
    assert client.post("/api/v1/platform/signals", json={**ok, "code": "ALPHA-1"}, headers=ha).status_code == 409
    # 非法 PAMM 链接 / 非法编码 / 非法风险等级 / 非法日期 → 422
    assert client.post("/api/v1/platform/signals", json={**ok, "code": "v1", "pamm_url": "javascript:alert(1)"}, headers=ha).status_code == 422
    assert client.post("/api/v1/platform/signals", json={**ok, "code": "Bad Code"}, headers=ha).status_code == 422
    assert client.post("/api/v1/platform/signals", json={**ok, "code": "v2", "risk_level": "extreme"}, headers=ha).status_code == 422
    assert client.post("/api/v1/platform/signals", json={**ok, "code": "v3", "start_date": "2026/01/01"}, headers=ha).status_code == 422
    assert client.post("/api/v1/platform/signals", json={**ok, "code": "v4", "stat_win_rate": "150"}, headers=ha).status_code == 422
    # 上架时券商不存在 → 400
    assert client.post("/api/v1/platform/signals", json={**ok, "code": "v5", "broker_id": 99999}, headers=ha).status_code == 400
    # 上架时缺 PAMM 链接 → 400
    assert client.post("/api/v1/platform/signals", json={**ok, "code": "v6", "pamm_url": ""}, headers=ha).status_code == 400
    # 上架时缺券商 → 400
    assert client.post("/api/v1/platform/signals", json={**ok, "code": "v7", "broker_id": None}, headers=ha).status_code == 400
    # PATCH 改 code 撞已有 → 409；PATCH 不存在 → 404
    sid = r.json()["id"]
    assert client.patch(f"/api/v1/platform/signals/{sid}", json={"code": "alpha-1x"}, headers=ha).status_code == 200
    r2 = client.post("/api/v1/platform/signals", json={**ok, "code": "beta-1", "master_account": "M-20002"}, headers=ha).json()
    assert client.patch(f"/api/v1/platform/signals/{r2['id']}", json={"code": "alpha-1x"}, headers=ha).status_code == 409
    assert client.patch("/api/v1/platform/signals/99999", json={"name": "x"}, headers=ha).status_code == 404
    assert client.delete("/api/v1/platform/signals/99999", headers=ha).status_code == 404


def test_signal_table_rls_readonly_for_app_role(client):
    """平台自营信号源（tenant_id IS NULL）在数据库层仍只读：无租户上下文的会话能 SELECT，但 INSERT 被 RLS 拒绝。

    2027-01 起 signal_sources 新增租户写策略（见 tests/test_rls_signal_write.py）：
    租户会话可写自己租户的行，平台自营（tenant_id NULL）仍只由超管维护。
    """
    ha, _hl, _hm, b = _setup(client)
    ok = {**BASE_SIGNAL, "broker_id": b["id"], "pamm_url": "https://pamm.example.com/s/1", "status": "raising"}
    assert client.post("/api/v1/platform/signals", json=ok, headers=ha).status_code == 200
    if not rls_enabled():
        pytest.skip("RLS 未启用")
    db = SessionLocal()
    try:
        rows = db.scalars(select(SignalSource)).all()
        assert [x.code for x in rows] == ["alpha-1"]
        db.add(SignalSource(code="hacked", name="越权写入", status="running"))
        with pytest.raises(SQLAlchemyError):
            db.commit()
        db.rollback()
    finally:
        db.close()
