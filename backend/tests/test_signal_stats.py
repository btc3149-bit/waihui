"""信号源业绩自动计算（步骤 3）测试：纯函数口径 + 结算流水聚合 + 导入自动刷新 + 人工兜底 + 权限。"""
from datetime import date
from decimal import Decimal

import pytest

from app.engine.signal_stats import compute_signal_stats
from app.database import rls_enabled  # noqa: F401  (确保测试环境加载)

from .conftest import ack_disclosure, admin_headers, create_member, create_tenant, login

BROKER = {"name": "EC Markets", "code": "ecmarkets", "website": "https://www.ecmarkets.com", "access_modes": ["mt5", "csv"]}


def _signal_body(broker_id, code="ec-alpha", master="M-100", **extra):
    return {
        "code": code,
        "name": "EC 稳健一号",
        "status": "raising",
        "broker_id": broker_id,
        "master_account": master,
        "pamm_url": f"https://pamm.ecmarkets.com/share/{code}",
        "strategy_type": "趋势",
        "risk_level": "medium",
        "base_capital": "10000",
        "start_date": "2026-01-01",
        **extra,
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
                {
                    "investor_account": acct,
                    "member_username": member,
                    "net_profit": pnl,
                    "performance_fee": fee,
                    "hwm_flag": False,
                }
                for acct, member, pnl, fee in items
            ],
            "adjustments": [],
        },
        headers=leader_headers,
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_compute_signal_stats_pure():
    periods = [
        {"period": "2026-01", "pnl": Decimal("500"), "n_win": 3, "n_nonzero": 4},
        {"period": "2026-02", "pnl": Decimal("-1000"), "n_win": 1, "n_nonzero": 4},
        {"period": "2026-03", "pnl": Decimal("700"), "n_win": 2, "n_nonzero": 2},
    ]
    s = compute_signal_stats(periods, Decimal("10000"), start_date="2026-01-01", today=date(2026, 4, 1))
    assert s["return_total"] == Decimal("2.0000")  # (+500-1000+700)/10000 = 2%
    assert s["return_1m"] == Decimal("7.0000")  # 2026-03 only
    assert s["return_3m"] == Decimal("2.0000")  # 2026-01..03
    assert s["return_6m"] == Decimal("2.0000")
    assert s["return_12m"] == Decimal("2.0000")
    # 峰值 1.05 → 谷底 0.95：(1.05-0.95)/1.05*100 = 9.5238…
    assert s["max_drawdown"] == Decimal("9.5238")
    # 胜率：(3+1+2)/(4+4+2)*100 = 60%
    assert s["win_rate"] == Decimal("60.0000")
    assert s["running_days"] == 90
    curve = s["equity_curve"]
    assert [c["period"] for c in curve] == ["2026-01", "2026-02", "2026-03"]
    assert curve[0]["nav"] == "1.05000000" and curve[1]["nav"] == "0.95000000" and curve[2]["nav"] == "1.02000000"
    assert curve[0]["pnl"] == "500.00000000" and curve[1]["return_pct"] == "-10.0000"

    # 未填 start_date：按最早周期 1 号起算；空数据返回 None；基准资金必须 > 0
    s2 = compute_signal_stats(periods, Decimal("10000"), today=date(2026, 1, 11))
    assert s2["running_days"] == 10
    assert compute_signal_stats([], Decimal("10000")) is None
    with pytest.raises(ValueError):
        compute_signal_stats(periods, Decimal("0"))


def test_signal_stats_auto_from_flows_import_refresh_and_manual_fallback(client):
    ha = admin_headers(client)
    b = client.post("/api/v1/platform/brokers", json=BROKER, headers=ha).json()
    create_tenant(client, ha, "stats-a", "stats_leader")
    hl = login(client, "stats_leader", "leader-pass1")
    create_member(client, hl, "stats_m1")
    hm = login(client, "stats_m1", "member-pass1")
    ack_disclosure(client, hm)

    # 建一个上架信号源（绑定 EC Markets + master M-100），此时无流水
    r = client.post("/api/v1/platform/signals", json=_signal_body(b["id"], "ec-alpha", "M-100", start_date=""), headers=ha)
    assert r.status_code == 200, r.text
    sig = r.json()
    assert sig["stats_source"] == "none" and Decimal(sig["base_capital"]) == Decimal("10000")

    # 无匹配流水时重算 → 400，不改动业绩
    r = client.post(f"/api/v1/platform/signals/{sig['id']}/recompute-stats", headers=ha)
    assert r.status_code == 400 and "无匹配结算流水" in r.json()["detail"]

    # 先人工录入业绩（兜底）→ manual
    r = client.patch(
        f"/api/v1/platform/signals/{sig['id']}",
        json={"stat_return_total": "1.5", "stat_max_drawdown": "0.5", "stat_win_rate": "50"},
        headers=ha,
    )
    assert r.status_code == 200 and r.json()["stats_source"] == "manual"

    # 导入 2026-01 流水（券商名与信号源绑定券商一致 + master 一致）→ 自动刷新为 auto
    _import(client, hl, "2026-01", "EC Markets", "M-100", [("880001", "stats_m1", "500", "100")])
    d = client.get(f"/api/v1/catalog/signals/{sig['id']}", headers=hm)
    assert d.status_code == 200
    j = d.json()
    assert j["stats_source"] == "auto" and j["has_stats"] is True
    assert Decimal(j["stats"]["return_total"]) == Decimal("5")  # 500/10000
    assert Decimal(j["stats"]["return_1m"]) == Decimal("5")
    assert Decimal(j["stats"]["max_drawdown"]) == Decimal("0")
    assert Decimal(j["stats"]["win_rate"]) == Decimal("100")
    assert j["stats"]["followers"] == 1
    assert j["stats"]["running_days"] >= 0
    assert len(j["equity_curve"]) == 1 and j["equity_curve"][0]["nav"] == "1.05000000"

    # 再导入 2026-02 亏损流水 → 再次自动刷新：累计 3%，回撤 1.9048%
    _import(client, hl, "2026-02", "EC Markets", "M-100", [("880001", "stats_m1", "-200", "0")])
    j = client.get(f"/api/v1/catalog/signals/{sig['id']}", headers=hm).json()
    assert Decimal(j["stats"]["return_total"]) == Decimal("3")
    assert Decimal(j["stats"]["return_1m"]) == Decimal("-2")  # 最新周期 2026-02 只有 -200
    assert Decimal(j["stats"]["max_drawdown"]) == Decimal("1.9048")
    assert len(j["equity_curve"]) == 2
    assert j["equity_curve"][1]["nav"] == "1.03000000"

    # 不同 master 或不同券商的流水不影响该信号源
    _import(client, hl, "2026-03", "EC Markets", "M-OTHER", [("880009", "stats_m1", "9999", "100")])
    j2 = client.get(f"/api/v1/catalog/signals/{sig['id']}", headers=hm).json()
    assert j2["stats"]["return_total"] == j["stats"]["return_total"]

    # 券商匹配放宽：结算单 broker 填券商编码（大小写/首尾空格不同）且 master 带空格，也能匹配同一信号源并自动刷新
    _import(client, hl, "2026-04", "  ecmarkets ", " M-100 ", [("880001", "stats_m1", "100", "20")])
    j_alias = client.get(f"/api/v1/catalog/signals/{sig['id']}", headers=hm).json()
    assert [c["period"] for c in j_alias["equity_curve"]] == ["2026-01", "2026-02", "2026-04"]
    assert Decimal(j_alias["stats"]["return_total"]) == Decimal("4")  # (500-200+100)/10000

    # 权限：团队长 / 会员不能调重算
    assert client.post(f"/api/v1/platform/signals/{sig['id']}/recompute-stats", headers=hl).status_code == 403
    assert client.post("/api/v1/platform/signals/recompute-stats", headers=hm).status_code == 403

    # 超管单条重算 / 全部重算
    r = client.post(f"/api/v1/platform/signals/{sig['id']}/recompute-stats", headers=ha)
    assert r.status_code == 200 and r.json()["stats_source"] == "auto"
    # 人工兜底：另一条无流水的信号源保留人工业绩，全量重算时跳过它
    r2 = client.post("/api/v1/platform/signals", json=_signal_body(b["id"], "ec-beta", "M-NONE"), headers=ha).json()
    client.patch(
        f"/api/v1/platform/signals/{r2['id']}",
        json={"stat_return_total": "8.8", "stat_max_drawdown": "1.1", "stat_win_rate": "55"},
        headers=ha,
    )
    r = client.post("/api/v1/platform/signals/recompute-stats", headers=ha)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["total"] == 2 and out["computed"] == 1
    skipped = [x for x in out["results"] if x["code"] == "ec-beta"][0]
    assert skipped["computed"] is False and "无匹配结算流水" in skipped["reason"]
    jb = client.get(f"/api/v1/catalog/signals/{r2['id']}", headers=hm).json()
    assert jb["stats_source"] == "manual" and Decimal(jb["stats"]["return_total"]) == Decimal("8.8")

    # 重算审计留痕
    acts = {x["action"] for x in client.get("/api/v1/platform/audit-logs?action=signal.recompute", headers=ha).json()}
    assert {"signal.recompute", "signal.recompute_all"} <= acts
