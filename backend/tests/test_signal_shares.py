"""信号源分成（步骤 4）测试：平台 20% 内单列、按租户明细、比例可调、线下结算状态机、月结联动、唯一绑定与 RLS。"""
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.database import SessionLocal, rls_enabled
from app.models import SignalShare

from .conftest import admin_headers, create_member, create_tenant, login

PERIOD = "2026-01"
PERIOD2 = "2026-02"
BROKER = {"name": "EC Markets", "code": "ecmarkets", "website": "https://www.ecmarkets.com", "access_modes": ["mt5", "csv"], "is_partner": True}
BROKER_NONPARTNER = {"name": "任意券商 OnlyRead", "code": "onlyread", "website": "", "access_modes": ["mt5"], "is_partner": False}


def _d(x) -> Decimal:
    return Decimal(x)


def _signal(code, broker_id, master, pct="25", status="raising"):
    return {
        "code": code,
        "name": f"信号源 {code}",
        "status": status,
        "broker_id": broker_id,
        "master_account": master,
        "pamm_url": f"https://pamm.ecmarkets.com/share/{code}",
        "platform_share_pct": pct,
    }


def _import(client, leader_headers, period, broker, master, items):
    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": period,
            "broker": broker,
            "master_account": master,
            "source": "manual",
            "items": [
                {"investor_account": acct, "member_username": member, "net_profit": pnl, "performance_fee": fee}
                for acct, member, pnl, fee in items
            ],
            "adjustments": [],
        },
        headers=leader_headers,
    )
    assert r.status_code == 200, r.text


def _setup(client):
    ha = admin_headers(client)
    b = client.post("/api/v1/platform/brokers", json=BROKER, headers=ha).json()
    create_tenant(client, ha, "sh-a", "sh_leader_a")
    create_tenant(client, ha, "sh-b", "sh_leader_b")
    ha_l = login(client, "sh_leader_a", "leader-pass1")
    hb_l = login(client, "sh_leader_b", "leader-pass1")
    create_member(client, ha_l, "sh_m1")
    create_member(client, hb_l, "sh_m2")
    # 两个租户各有同一券商同一 master 的流水：客户利润 1000 / 500
    _import(client, ha_l, PERIOD, "EC Markets", "M-S1", [("880001", "sh_m1", "1000", "200")])
    _import(client, hb_l, PERIOD, "EC Markets", "M-S1", [("880002", "sh_m2", "500", "100")])
    # 另一 master 的流水（不应计入 M-S1 的信号源）
    _import(client, ha_l, PERIOD, "EC Markets", "M-S2", [("880003", "sh_m1", "4000", "800")])
    return ha, ha_l, hb_l, b


def test_signal_share_generate_adjust_and_settle(client):
    ha, hl, _hb, b = _setup(client)
    sig = client.post("/api/v1/platform/signals", json=_signal("sh-alpha", b["id"], "M-S1", "25"), headers=ha)
    assert sig.status_code == 200, sig.text
    sig = sig.json()
    assert _d(sig["platform_share_pct"]) == Decimal("25")

    # 未登录/团队长无权访问分成台账
    assert client.get("/api/v1/platform/signal-shares").status_code == 401
    for h in (hl,):
        assert client.get("/api/v1/platform/signal-shares", headers=h).status_code == 403
        assert client.post("/api/v1/platform/signal-shares/generate", json={"period": PERIOD}, headers=h).status_code == 403

    # 生成：租户 A 利润 1000→平台费 200→分成 50；租户 B 利润 500→平台费 100→分成 25；合计 75，平台留存 225
    r = client.post("/api/v1/platform/signal-shares/generate", json={"period": PERIOD}, headers=ha)
    assert r.status_code == 200, r.text
    rows = r.json()
    assert len(rows) == 1
    row = rows[0]
    assert row["signal_code"] == "sh-alpha" and row["period"] == PERIOD and row["status"] == "accrued"
    assert _d(row["customer_profit"]) == Decimal("1500")
    assert _d(row["platform_fee"]) == Decimal("300")
    assert _d(row["share_pct"]) == Decimal("25")
    assert _d(row["share_amount"]) == Decimal("75")
    assert _d(row["platform_retained"]) == Decimal("225")
    assert len(row["details"]) == 2
    by_code = {d["tenant_code"]: d for d in row["details"]}
    assert _d(by_code["sh-a"]["customer_profit"]) == Decimal("1000") and _d(by_code["sh-a"]["share_amount"]) == Decimal("50")
    assert _d(by_code["sh-b"]["customer_profit"]) == Decimal("500") and _d(by_code["sh-b"]["share_amount"]) == Decimal("25")

    # 幂等：再生成同一周期不新增行，id 不变
    row2 = client.post("/api/v1/platform/signal-shares/generate", json={"period": PERIOD}, headers=ha).json()[0]
    assert row2["id"] == row["id"] and _d(row2["share_amount"]) == Decimal("75")

    # 分成比例可调：改成 50% → 重新生成 → 分成 150、留存 150
    assert client.patch(f"/api/v1/platform/signals/{sig['id']}", json={"platform_share_pct": "50"}, headers=ha).status_code == 200
    row3 = client.post("/api/v1/platform/signal-shares/generate", json={"period": PERIOD}, headers=ha).json()[0]
    assert row3["id"] == row["id"] and _d(row3["share_amount"]) == Decimal("150") and _d(row3["platform_retained"]) == Decimal("150")

    # 线下结算：标记 settled（带备注）
    r = client.patch(f"/api/v1/platform/signal-shares/{row['id']}", json={"status": "settled", "note": "线下 USDT 转账 #001"}, headers=ha)
    assert r.status_code == 200, r.text
    settled = r.json()
    assert settled["status"] == "settled" and settled["settled_at"] and settled["settled_note"] == "线下 USDT 转账 #001"

    # 已结算行重新生成时跳过不改（即使比例改成 100%）
    assert client.patch(f"/api/v1/platform/signals/{sig['id']}", json={"platform_share_pct": "100"}, headers=ha).status_code == 200
    rows = client.post("/api/v1/platform/signal-shares/generate", json={"period": PERIOD}, headers=ha).json()
    assert rows[0]["skipped"] == "已结算" and _d(rows[0]["share_amount"]) == Decimal("150")

    # 恢复未结算 → 重新生成按 100% 刷新为 300、留存 0
    r = client.patch(f"/api/v1/platform/signal-shares/{row['id']}", json={"status": "accrued"}, headers=ha)
    assert r.status_code == 200 and r.json()["status"] == "accrued" and r.json()["settled_at"] is None
    row4 = client.post("/api/v1/platform/signal-shares/generate", json={"period": PERIOD}, headers=ha).json()[0]
    assert _d(row4["share_amount"]) == Decimal("300") and _d(row4["platform_retained"]) == Decimal("0")

    # 查询筛选：period / status / signal_id
    assert len(client.get(f"/api/v1/platform/signal-shares?period={PERIOD}", headers=ha).json()) == 1
    assert client.get("/api/v1/platform/signal-shares?period=2030-01", headers=ha).json() == []
    assert len(client.get(f"/api/v1/platform/signal-shares?status=accrued&signal_id={sig['id']}", headers=ha).json()) == 1
    assert client.get("/api/v1/platform/signal-shares?status=settled", headers=ha).json() == []

    # 有分成台账记录时禁止删除信号源（FK 保护，保留审计痕迹）
    r = client.delete(f"/api/v1/platform/signals/{sig['id']}", headers=ha)
    assert r.status_code == 409 and "分成台账" in r.json()["detail"]

    # 信号源下线后重新生成：未结算行被清理（不再 accrual）
    assert client.patch(f"/api/v1/platform/signals/{sig['id']}", json={"status": "offline"}, headers=ha).status_code == 200
    assert client.post("/api/v1/platform/signal-shares/generate", json={"period": PERIOD}, headers=ha).json() == []
    assert client.get(f"/api/v1/platform/signal-shares?period={PERIOD}", headers=ha).json() == []
    # 未结算分成行清理后即可删除信号源
    assert client.delete(f"/api/v1/platform/signals/{sig['id']}", headers=ha).status_code == 200

    # 审计留痕
    acts = {x["action"] for x in client.get("/api/v1/platform/audit-logs?action=signal_share.", headers=ha).json()}
    assert {"signal_share.generate", "signal_share.settle", "signal_share.unsettle"} <= acts


def test_signal_share_monthly_close_and_validation(client):
    ha, hl, _hb, b = _setup(client)
    # 参数校验：分成比例 0~100；period 格式；不存在 id
    assert client.post("/api/v1/platform/signals", json=_signal("bad-1", b["id"], "M-1", "101"), headers=ha).status_code == 422
    assert client.post("/api/v1/platform/signals", json=_signal("bad-2", b["id"], "M-1", "-0.1"), headers=ha).status_code == 422
    assert client.post("/api/v1/platform/signal-shares/generate", json={"period": "2026/01"}, headers=ha).status_code == 422
    assert client.patch("/api/v1/platform/signal-shares/99999", json={"status": "settled"}, headers=ha).status_code == 404
    assert client.post("/api/v1/platform/signal-shares/generate", json={"period": "2030-01"}, headers=ha).json() == []

    # 唯一绑定：同一「券商 + master」只能绑一个信号源（草稿也算）
    s1 = client.post("/api/v1/platform/signals", json=_signal("uniq-1", b["id"], "M-S1", "10"), headers=ha).json()
    r = client.post("/api/v1/platform/signals", json=_signal("uniq-2", b["id"], "M-S1", "10", status="draft"), headers=ha)
    assert r.status_code == 409 and "uniq-1" in r.json()["detail"]
    # 不同 master / 空 master 允许
    s3 = client.post("/api/v1/platform/signals", json=_signal("uniq-3", b["id"], "M-OTHER", "10"), headers=ha)
    assert s3.status_code == 200
    s4 = client.post("/api/v1/platform/signals", json={**_signal("uniq-4", b["id"], "", "0", status="draft")}, headers=ha)
    assert s4.status_code == 200
    # PATCH 改到已占用的 master → 409；改自己其它字段不算冲突
    r = client.patch(f"/api/v1/platform/signals/{s3.json()['id']}", json={"master_account": "M-S1"}, headers=ha)
    assert r.status_code == 409
    r = client.patch(f"/api/v1/platform/signals/{s1['id']}", json={"name": "改名"}, headers=ha)
    assert r.status_code == 200

    # 月结（月结全自动）同时生成信号源分成：uniq-1 10% → 1500×20%×10% = 30
    r = client.post(f"/api/v1/platform/periods/{PERIOD}/close", headers=ha)
    assert r.status_code == 200, r.text
    out = r.json()
    shares = out.get("signal_shares")
    assert shares and len(shares) == 1
    assert shares[0]["signal_code"] == "uniq-1" and _d(shares[0]["share_amount"]) == Decimal("30")
    # 团队计酬池 / 平台结算口径不变：平台 20% 结算单仍按客户利润 20% 计（sh-a: 1000+4000=5000 → 1000）
    ps = {p["tenant_code"]: p for p in out["platform_settlements"]}
    assert _d(ps["sh-a"]["platform_share"]) == Decimal("1000")


def test_signal_shares_table_rls_readonly_for_app_role(client):
    """信号源分成台账对应用角色只读：无租户上下文可 SELECT，INSERT 被 RLS 拒绝。"""
    ha, _hl, _hb, b = _setup(client)
    assert client.post("/api/v1/platform/signals", json=_signal("rls-sh", b["id"], "M-S1", "20"), headers=ha).status_code == 200
    rows = client.post("/api/v1/platform/signal-shares/generate", json={"period": PERIOD}, headers=ha).json()
    assert len(rows) == 1
    if not rls_enabled():
        pytest.skip("RLS 未启用")
    db = SessionLocal()
    try:
        got = db.scalars(select(SignalShare)).all()
        assert [x.signal_code for x in got] == ["rls-sh"]
        db.add(SignalShare(signal_source_id=1, period="2099-01", signal_code="hack", status="accrued"))
        with pytest.raises(SQLAlchemyError):
            db.commit()
        db.rollback()
    finally:
        db.close()


def test_signal_share_skips_non_partner_broker(client):
    """采集开放、跟单收口：非合作券商（is_partner=False）信号可上架展示业绩，但分成台账不生成。"""
    ha = admin_headers(client)
    bp = client.post("/api/v1/platform/brokers", json=BROKER, headers=ha).json()
    bn = client.post("/api/v1/platform/brokers", json=BROKER_NONPARTNER, headers=ha).json()
    assert bp["is_partner"] is True and bn["is_partner"] is False
    create_tenant(client, ha, "sh-np", "sh_np_leader")
    hl = login(client, "sh_np_leader", "leader-pass1")
    create_member(client, hl, "sh_np_m1")
    _import(client, hl, PERIOD, "任意券商 OnlyRead", "M-NP1", [("890001", "sh_np_m1", "800", "160")])

    snp = client.post("/api/v1/platform/signals", json=_signal("np-only", bn["id"], "M-NP1", "25"), headers=ha)
    assert snp.status_code == 200, snp.text
    snp = snp.json()
    # 目录投影：非合作券商 → followable=False（业绩是否已有聚合不在此断言，见 test_signal_stats）
    detail = client.get(f"/api/v1/catalog/signals/{snp['id']}", headers=hl).json()
    assert detail["followable"] is False and detail["broker"]["is_partner"] is False

    # 分成台账不生成；月结也不生成
    assert client.post("/api/v1/platform/signal-shares/generate", json={"period": PERIOD}, headers=ha).json() == []
    out = client.post(f"/api/v1/platform/periods/{PERIOD}/close", headers=ha).json()
    assert out.get("signal_shares") == []
    # 合作券商对照：同样口径生成正常
    _import(client, hl, PERIOD, "EC Markets", "M-P1", [("890002", "sh_np_m1", "600", "120")])
    sp = client.post("/api/v1/platform/signals", json=_signal("np-partner", bp["id"], "M-P1", "25"), headers=ha)
    assert sp.status_code == 200
    rows = client.post("/api/v1/platform/signal-shares/generate", json={"period": PERIOD}, headers=ha).json()
    assert len(rows) == 1 and rows[0]["signal_code"] == "np-partner"
    assert _d(rows[0]["share_amount"]) == Decimal("30")
    # 券商改回合作 → 未结算行重新生成（is_partner 变更即时生效）
    assert client.patch(f"/api/v1/platform/brokers/{bn['id']}", json={"is_partner": True}, headers=ha).status_code == 200
    rows = client.post("/api/v1/platform/signal-shares/generate", json={"period": PERIOD}, headers=ha).json()
    assert {r["signal_code"] for r in rows} == {"np-partner", "np-only"}
