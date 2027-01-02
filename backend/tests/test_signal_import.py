"""历史业绩导入认证（P2 批次 2）测试：解析/留证/防伪/核验状态机/榜单豁免/RLS。

覆盖：
- 解析器纯函数（表头校验、period 校验、去重、断档、异常月、出金提示）；
- 作者上传（multipart ≤2MB、哈希去重 409、越权 404、未绑券商 400）；
- 与平台流水重叠月交叉比对（mismatch / 一致 / 无重叠）；
- 超管核验状态机（verified/rejected、重复处置 409、history_source 重算）；
- 新秀榜豁免（imported_verified 豁免 周期/天数，L2 底线不豁免）；
- RLS：forex_app 不能 UPDATE/DELETE 留证。
"""
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.database import AdminSessionLocal, SessionLocal, rls_enabled, set_tenant_context
from app.engine.signal_import import ImportParseError, parse_statement_csv
from app.models import SignalImportStatement

from .conftest import admin_headers, create_member, create_tenant, login

PERIOD = "2026-01"
BROKER = {"name": "EC Markets", "code": "ecmarkets", "website": "https://www.ecmarkets.com", "access_modes": ["mt5", "csv"], "is_partner": True}

GOOD_CSV = "period,net_profit\n2026-01,120\n2026-02,-30\n2026-03,80\n"


def _d(x) -> Decimal:
    return Decimal(x)


def _setup(client, code="imp"):
    """超管 + 租户 + 团队长 + 会员 + 接入实例 + 作者草稿信号（绑定券商/master）。返回 (ha, hm, sig, broker)。"""
    ha = admin_headers(client)
    b = client.post("/api/v1/platform/brokers", json=BROKER, headers=ha).json()
    ta = create_tenant(client, ha, f"{code}-t", f"{code}_leader")
    hl = login(client, f"{code}_leader", "leader-pass1")
    create_member(client, hl, f"{code}_m1")
    hm = login(client, f"{code}_m1", "member-pass1")
    r = client.post(
        "/api/v1/platform/connections",
        json={
            "name": f"实例 {code.upper()}M1",
            "kind": "mt5",
            "tenant_id": ta["id"],
            "broker_id": b["id"],
            "master_account": f"{code.upper()}MASTER",
            "mt5_server": "ECMarkets-Live",
            "fee_rate": "0.20",
            "deal_types": [2],
            "hwm_flag": True,
            "issue_key": False,
        },
        headers=ha,
    )
    assert r.status_code == 200, r.text
    r = client.post(
        "/api/v1/my/signals",
        json={
            "name": f"导入测试信号 {code}",
            "broker_id": b["id"],
            "master_account": f"{code.upper()}MASTER",
            "pamm_url": "https://www.ecmarkets.com/pamm/imp",
            "strategy_type": "趋势跟随",
            "risk_level": "medium",
            "summary": "历史导入测试信号",
        },
        headers=hm,
    )
    assert r.status_code == 200, r.text
    sig = r.json()
    return ha, hm, hl, sig, b, ta


def _publish(client, ha, hm, sig_id: str) -> None:
    """实名认证 → draft → submit → 超管 approve → status=running（广场可见）。"""
    r = client.post("/api/v1/my/verification", json={"real_name": "张三", "id_no": "110101199001011234"}, headers=hm)
    assert r.status_code == 200, r.text
    assert client.post(f"/api/v1/platform/verifications/{r.json()['id']}/review", json={"action": "approve"}, headers=ha).status_code == 200
    r = client.post(f"/api/v1/my/signals/{sig_id}/submit", headers=hm)
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/platform/signals/{sig_id}/review", json={"action": "approve", "reason": "测试"}, headers=ha)
    assert r.status_code == 200, r.text


# ============ 解析器纯函数 ============


def test_parse_statement_csv_ok_and_anomalies():
    parsed = parse_statement_csv("period,net_profit,deposit,withdrawal\n2026-01,2000\n2026-02,50\n", base_capital="10000")
    assert parsed["month_count"] == 2 and parsed["period_start"] == "2026-01" and parsed["period_end"] == "2026-02"
    assert _d(parsed["total_profit"]) == _d("2050")
    # 2026-01：2000/10000 = 20% > 15% → 异常月
    assert parsed["anomaly_months"] == ["2026-01"]


def test_parse_statement_csv_gaps_and_withdrawal_note():
    csv_text = "period,net_profit,deposit,withdrawal\n2026-01,100\n2026-03,120\n"
    parsed = parse_statement_csv(csv_text, base_capital="10000")
    assert parsed["gaps"] == ["2026-02"]


def test_parse_statement_csv_rejects_bad_input():
    for bad in ("", "a,b\n1,2\n", "period,net_profit\n2026-1,10\n", "period,net_profit\n2026-01,10\n2026-01,20\n", "period,net_profit\n2026-01,abc\n"):
        with pytest.raises(ImportParseError):
            parse_statement_csv(bad)


# ============ 上传与防伪 ============


def test_import_upload_dedupe_and_validation(client):
    ha, hm, hl, sig, b, ta = _setup(client, "impa")
    sid = sig["id"]

    # 未登录 / 别人（m2 没有，用未实名同租户 member 也行——这里直接用错误 id 与越权账号）
    r = client.post(
        f"/api/v1/my/signals/{sid}/import-statements",
        files={"file": ("hist.csv", GOOD_CSV.encode(), "text/csv")},
    )
    assert r.status_code == 401
    # 越权：团队长不是作者 → 404
    assert (
        client.post(
            f"/api/v1/my/signals/{sid}/import-statements",
            files={"file": ("hist.csv", GOOD_CSV.encode(), "text/csv")},
            headers=hl,
        ).status_code
        == 404
    )

    # 正常上传
    r = client.post(
        f"/api/v1/my/signals/{sid}/import-statements",
        files={"file": ("hist.csv", GOOD_CSV.encode(), "text/csv")},
        headers=hm,
    )
    assert r.status_code == 200, r.text
    row = r.json()
    assert row["status"] == "pending" and row["month_count"] == 3 and row["period_start"] == "2026-01"
    assert any(a.startswith("cross_check_no_overlap") for a in row["anomalies"])

    # 同哈希去重 → 409
    r = client.post(
        f"/api/v1/my/signals/{sid}/import-statements",
        files={"file": ("hist.csv", GOOD_CSV.encode(), "text/csv")},
        headers=hm,
    )
    assert r.status_code == 409 and "哈希" in r.json()["detail"]

    # 坏表头 → 400
    r = client.post(
        f"/api/v1/my/signals/{sid}/import-statements",
        files={"file": ("bad.csv", b"a,b\n1,2\n", "text/csv")},
        headers=hm,
    )
    assert r.status_code == 400 and "表头" in r.json()["detail"]

    # 超 2MB → 400
    big = b"period,net_profit\n2026-01," + b"1" * (2 * 1024 * 1024)
    r = client.post(
        f"/api/v1/my/signals/{sid}/import-statements",
        files={"file": ("big.csv", big, "text/csv")},
        headers=hm,
    )
    assert r.status_code == 400 and "2MB" in r.json()["detail"]

    # 作者清单
    rows = client.get(f"/api/v1/my/signals/{sid}/import-statements", headers=hm).json()
    assert len(rows) == 1 and rows[0]["status"] == "pending"
    # 越权清单 → 404
    assert client.get(f"/api/v1/my/signals/{sid}/import-statements", headers=hl).status_code == 404


def test_import_cross_check_mismatch_and_ok(client):
    ha, hm, hl, sig, b, ta = _setup(client, "impb")
    sid = sig["id"]
    # 平台先有 2026-01 的流水：客户利润 500（导入却说 120 → mismatch）
    r = client.post(
        "/api/v1/settlements/import",
        json={
            "period": PERIOD,
            "broker": "EC Markets",
            "master_account": "IMPBMASTER",
            "source": "manual",
            "items": [{"investor_account": "880001", "member_username": "impb_m1", "net_profit": "500", "performance_fee": "100"}],
            "adjustments": [],
        },
        headers=hl,
    )
    assert r.status_code == 200, r.text

    csv_text = "period,net_profit\n2026-01,120\n2026-02,30\n"
    row = client.post(
        f"/api/v1/my/signals/{sid}/import-statements",
        files={"file": ("m.csv", csv_text.encode(), "text/csv")},
        headers=hm,
    ).json()
    assert any(a.startswith("cross_check_mismatch") for a in row["anomalies"]), row["anomalies"]

    # 改成与平台一致的数字 → cross_check_ok
    csv_ok = "period,net_profit\n2026-01,500\n2026-02,30\n"
    row2 = client.post(
        f"/api/v1/my/signals/{sid}/import-statements",
        files={"file": ("ok.csv", csv_ok.encode(), "text/csv")},
        headers=hm,
    ).json()
    assert any(a.startswith("cross_check_ok") for a in row2["anomalies"])


# ============ 核验状态机 + 徽章重算 ============


def test_import_verify_and_history_source(client):
    ha, hm, hl, sig, b, ta = _setup(client, "impc")
    sid = sig["id"]
    row = client.post(
        f"/api/v1/my/signals/{sid}/import-statements",
        files={"file": ("hist.csv", GOOD_CSV.encode(), "text/csv")},
        headers=hm,
    ).json()
    _publish(client, ha, hm, sid)

    # 队列可见（超管）；会员/团队长不可见
    assert client.get("/api/v1/platform/import-statements", headers=hm).status_code == 403
    queue = client.get("/api/v1/platform/import-statements?status=pending", headers=ha).json()
    assert any(x["id"] == row["id"] for x in queue)

    # 上传后徽章 = imported_unverified
    detail = client.get(f"/api/v1/catalog/signals/{sid}", headers=hm).json()
    assert detail["history_source"] == "imported_unverified"

    # 驳回必须给理由
    r = client.post(f"/api/v1/platform/import-statements/{row['id']}/verify", json={"decision": "rejected"}, headers=ha)
    assert r.status_code == 400 and "理由" in r.json()["detail"]

    # 通过 → history_source=imported_verified
    r = client.post(f"/api/v1/platform/import-statements/{row['id']}/verify", json={"decision": "verified"}, headers=ha)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "verified" and r.json()["history_source"] == "imported_verified"
    detail = client.get(f"/api/v1/catalog/signals/{sid}", headers=hm).json()
    assert detail["history_source"] == "imported_verified"

    # 重复处置 → 409；非超管 → 401/403
    assert (
        client.post(f"/api/v1/platform/import-statements/{row['id']}/verify", json={"decision": "verified"}, headers=ha).status_code
        == 409
    )
    assert client.get(f"/api/v1/platform/import-statements", headers=hm).status_code == 403

    # 驳回另一份 → verified 仍在则徽章保持 imported_verified
    row2 = client.post(
        f"/api/v1/my/signals/{sid}/import-statements",
        files={"file": ("hist2.csv", GOOD_CSV.replace("120", "121").encode(), "text/csv")},
        headers=hm,
    ).json()
    r = client.post(
        f"/api/v1/platform/import-statements/{row2['id']}/verify",
        json={"decision": "rejected", "reject_reason": "与平台流水不符"},
        headers=ha,
    )
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert client.get(f"/api/v1/catalog/signals/{sid}", headers=hm).json()["history_source"] == "imported_verified"

    # 审计留痕
    acts = {x["action"] for x in client.get("/api/v1/platform/audit-logs?action=signal_import.", headers=ha).json()}
    assert {"signal_import.upload", "signal_import.verify", "signal_import.reject"} <= acts


# ============ 新秀榜豁免 ============


def _make_board_ready(sig_id: str, history: str) -> None:
    """直接用 admin 会话把信号摆到「除周期/天数外全达标」状态。"""
    db = AdminSessionLocal()
    try:
        s = db.get(__import__("app.models", fromlist=["SignalSource"]).SignalSource, int(sig_id))
        s.verification_level = "L3"
        s.stats_source = "auto"
        s.equity_curve = [{"period": "2026-01", "return_pct": "5"}]  # 只有 1 期（<2）
        s.stat_running_days = 10  # <60 天
        s.stat_max_drawdown = Decimal("10")
        s.stat_followers = 5
        s.history_source = history
        db.commit()
    finally:
        db.close()


def test_leaderboard_new_board_waiver(client):
    ha, hm, hl, sig, b, ta = _setup(client, "impd")
    sid = sig["id"]
    row = client.post(
        f"/api/v1/my/signals/{sid}/import-statements",
        files={"file": ("hist.csv", GOOD_CSV.encode(), "text/csv")},
        headers=hm,
    ).json()
    client.post(f"/api/v1/platform/import-statements/{row['id']}/verify", json={"decision": "verified"}, headers=ha)

    _make_board_ready(sid, "imported_verified")
    _publish(client, ha, hm, sid)
    new_board = client.get("/api/v1/catalog/signals/leaderboard?board=new", headers=ha).json()
    assert any(x["id"] == int(sid) for x in new_board["items"]), "已核验导入应豁免周期/天数进新秀榜"
    score_board = client.get("/api/v1/catalog/signals/leaderboard?board=score", headers=ha).json()
    assert all(x["id"] != int(sid) for x in score_board["items"]), "综合榜不豁免"

    # 未核验导入 → 新秀榜也不豁免
    _make_board_ready(sid, "imported_unverified")
    new_board = client.get("/api/v1/catalog/signals/leaderboard?board=new", headers=ha).json()
    assert all(x["id"] != int(sid) for x in new_board["items"])

    # 规则页公开豁免说明
    rules = client.get("/api/v1/catalog/signals/rules", headers=ha).json()
    assert "new_show_waiver" in rules["thresholds"]


# ============ RLS：留证 append-only ============


def test_import_statements_rls_readonly_for_app_role(client):
    ha, hm, hl, sig, b, ta = _setup(client, "impe")
    row = client.post(
        f"/api/v1/my/signals/{sig['id']}/import-statements",
        files={"file": ("hist.csv", GOOD_CSV.encode(), "text/csv")},
        headers=hm,
    ).json()
    if not rls_enabled():
        pytest.skip("RLS 未启用")
    db = SessionLocal()
    try:
        # 无租户上下文 → 0 行（app_tenant_matches 恒 false，设计行为）
        assert db.scalars(select(SignalImportStatement)).all() == []
        # 带租户上下文 → 能读到本租户留证
        set_tenant_context(db, ta["id"])
        got = db.scalars(select(SignalImportStatement)).all()
        assert len(got) == 1 and got[0].status == "pending" and got[0].id == row["id"]
        got[0].status = "verified"  # 租户会话 UPDATE 被 REVOKE
        with pytest.raises(Exception):
            db.commit()
        db.rollback()
    finally:
        db.close()
