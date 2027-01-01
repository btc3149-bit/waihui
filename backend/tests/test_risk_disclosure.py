"""风险揭示书确认（P1 第四批，合规缓解 G3）+ 会员信号分成上限（§8 第 6 项）。

覆盖：
1. 未勾选风险揭示书 → 广场（列表/详情/榜单）只给目录级信息：`stats_locked=true`、stats 全 None、
   equity_curve=[]、pamm_url=""、has_stats=false、榜单 score/factors 为空（榜单位次仍在）；
   超管后台接口不受限。
2. 勾选流程：旧版本 409；正确版本 200 且幂等（acked_at 不变）；勾选后业绩数字/净值曲线/PAMM 链接放开；
   留痕可查（超管 `/platform/risk-disclosure-acks`：version + ip + 时间），会员调该接口 403。
3. 开关 `member_signal.require_risk_ack=false` → 未勾选也放开；改回 true 又锁上；会员改不了平台参数。
4. 会员信号分成上限：`platform_share_pct` 超 `member_signal.max_share_pct` → 422（等于上限通过）；
   调低上限立即生效；平台自营信号不受限；会员接口不能自设比例（422）。
"""
from decimal import Decimal

from app.database import AdminSessionLocal
from app.models import SignalSource

from .conftest import ack_disclosure, admin_headers, create_member, create_tenant, login

BROKER = {"name": "EC Markets", "code": "ecmarkets", "website": "https://www.ecmarkets.com", "access_modes": ["mt5", "csv"]}


def _setup(client, code="rd"):
    ha = admin_headers(client)
    b = client.post("/api/v1/platform/brokers", json=BROKER, headers=ha).json()
    ta = create_tenant(client, ha, f"{code}-a", f"{code}_leader")
    hl = login(client, f"{code}_leader", "leader-pass1")
    create_member(client, hl, f"{code}_m1")
    hm = login(client, f"{code}_m1", "member-pass1")
    r = client.post(
        "/api/v1/platform/signals",
        json={
            "code": f"{code}-sig",
            "name": "演示信号",
            "status": "running",
            "broker_id": b["id"],
            "master_account": f"M-{code}",
            "pamm_url": "https://pamm.ecmarkets.com/rd",
            "strategy_type": "趋势",
            "risk_level": "medium",
            "stat_return_total": "12.5",
            "stat_max_drawdown": "6.4",
            "stat_running_days": 180,
        },
        headers=ha,
    )
    assert r.status_code == 200, r.text
    return ha, hl, hm, b, ta, r.json()


def _force(sid: int, **fields):
    db = AdminSessionLocal()
    try:
        row = db.get(SignalSource, sid)
        for k, v in fields.items():
            setattr(row, k, v)
        db.commit()
    finally:
        db.close()


def test_unacked_member_sees_catalog_only(client):
    ha, hl, hm, b, ta, sig = _setup(client, "rdlock")
    # 未登录 → 401；超管不走会员接口 → 403
    assert client.get("/api/v1/my/risk-disclosure").status_code == 401
    assert client.get("/api/v1/my/risk-disclosure", headers=ha).status_code == 403

    st = client.get("/api/v1/my/risk-disclosure", headers=hm).json()
    assert st["version"] == "v1" and st["acked"] is False and st["required"] is True
    assert st["acked_at"] is None and st["acked_version"] == ""
    assert len(st["sections"]) >= 4 and any("不代客理财" in x for x in st["sections"])

    # 广场列表：目录级信息在，业绩数字/净值曲线/PAMM 链接全抹掉
    lst = client.get("/api/v1/catalog/signals", headers=hm).json()
    assert [x["id"] for x in lst] == [sig["id"]]
    it = lst[0]
    assert it["stats_locked"] is True
    assert it["name"] == "演示信号" and it["risk_level"] == "medium" and it["strategy_type"] == "趋势"
    assert it["has_stats"] is False and it["stats_source"] == "none"
    assert it["pamm_url"] == "" and it["equity_curve"] == [] and it["stats_updated_at"] is None
    assert all(v is None for v in it["stats"].values())

    d = client.get(f"/api/v1/catalog/signals/{sig['id']}", headers=hm).json()
    assert d["stats_locked"] is True and d["stats"]["return_total"] is None
    assert d["has_stats"] is False and d["pamm_url"] == ""
    # 团队长同样是租户成员，未勾选一样锁
    assert client.get(f"/api/v1/catalog/signals/{sig['id']}", headers=hl).json()["stats_locked"] is True
    # 超管后台接口不受限（_admin_out 走 unlocked=True）
    adm = client.get("/api/v1/platform/signals", headers=ha).json()
    row = next(x for x in adm if x["id"] == sig["id"])
    assert row["stats_locked"] is False and Decimal(row["stats"]["return_total"]) == Decimal("12.5")


def test_ack_unlocks_and_is_audited(client):
    ha, hl, hm, b, ta, sig = _setup(client, "rdack")
    # 旧版本 → 409（提示重新阅读）
    r = client.post("/api/v1/my/risk-disclosure/ack", json={"version": "v0"}, headers=hm)
    assert r.status_code == 409 and "重新阅读" in r.json()["detail"]

    r = client.post("/api/v1/my/risk-disclosure/ack", json={"version": "v1"}, headers=hm)
    assert r.status_code == 200, r.text
    first = r.json()
    assert first["acked"] is True and first["version"] == "v1" and first["acked_at"]
    # 幂等：重复勾选不覆盖首次留痕
    again = client.post("/api/v1/my/risk-disclosure/ack", json={"version": "v1"}, headers=hm).json()
    assert again["acked_at"] == first["acked_at"]

    st = client.get("/api/v1/my/risk-disclosure", headers=hm).json()
    assert st["acked"] is True and st["acked_version"] == "v1" and st["acked_at"] == first["acked_at"]

    # 勾选后业绩数字 / 净值曲线 / PAMM 链接放开
    d = client.get(f"/api/v1/catalog/signals/{sig['id']}", headers=hm).json()
    assert d["stats_locked"] is False and d["pamm_url"] == "https://pamm.ecmarkets.com/rd"
    assert d["has_stats"] is True and Decimal(d["stats"]["return_total"]) == Decimal("12.5")

    # 留痕可查（超管）：user + 版本 + 时间 + IP
    acks = client.get("/api/v1/platform/risk-disclosure-acks", headers=ha).json()
    mine = [a for a in acks if a["username"] == "rdack_m1"]
    assert len(mine) == 1 and mine[0]["version"] == "v1" and mine[0]["tenant_id"] == ta["id"]
    assert mine[0]["created_at"] and "ip" in mine[0]
    assert client.get(f"/api/v1/platform/risk-disclosure-acks?user_id={mine[0]['user_id']}", headers=ha).json()
    # 会员不能查留痕清单
    assert client.get("/api/v1/platform/risk-disclosure-acks", headers=hm).status_code == 403
    # 没勾选的团队长仍锁定（留痕是按人不是按租户）
    assert client.get(f"/api/v1/catalog/signals/{sig['id']}", headers=hl).json()["stats_locked"] is True


def test_leaderboard_rank_visible_score_hidden_until_ack(client):
    ha, hl, hm, b, ta, _sig = _setup(client, "rdboard")
    r = client.post(
        "/api/v1/platform/signals",
        json={
            "code": "rdb-good",
            "name": "过门槛的信号",
            "status": "running",
            "broker_id": b["id"],
            "master_account": "M-RDB",
            "pamm_url": "https://pamm.ecmarkets.com/rdb",
        },
        headers=ha,
    )
    assert r.status_code == 200, r.text
    sid = r.json()["id"]
    _force(
        sid,
        verification_level="L2",
        stats_source="auto",
        equity_curve=[
            {"period": "2026-01", "pnl": "0", "nav": "1.0", "return_pct": "5"},
            {"period": "2026-02", "pnl": "0", "nav": "1.05", "return_pct": "3"},
        ],
        stat_return_total=Decimal("25"),
        stat_max_drawdown=Decimal("8"),
        stat_running_days=200,
    )

    locked = client.get("/api/v1/catalog/signals/leaderboard?board=score", headers=hm).json()
    assert locked["stats_locked"] is True
    top = locked["items"][0]
    assert top["id"] == sid and top["rank"] == 1  # 榜单位次仍可见（目录级）
    assert top["score"] is None and top["factors"] == {} and top["abnormal"] is None
    assert top["stats"]["return_total"] is None and top["equity_curve"] == [] and top["pamm_url"] == ""
    profit = client.get("/api/v1/catalog/signals/leaderboard?board=profit", headers=hm).json()
    assert profit["stats_locked"] is True and profit["items"][0]["profit_total"] is None

    ack_disclosure(client, hm)
    open_ = client.get("/api/v1/catalog/signals/leaderboard?board=score", headers=hm).json()
    assert open_["stats_locked"] is False
    top = open_["items"][0]
    assert top["id"] == sid and top["score"] is not None and top["factors"]
    assert Decimal(top["stats"]["return_total"]) == Decimal("25") and len(top["equity_curve"]) == 2


def test_switch_off_unlocks_for_everyone(client):
    ha, hl, hm, b, ta, sig = _setup(client, "rdsw")
    r = client.put("/api/v1/platform/settings/member_signal.require_risk_ack", json={"value": False}, headers=ha)
    assert r.status_code == 200 and r.json()["value"] is False

    d = client.get(f"/api/v1/catalog/signals/{sig['id']}", headers=hm).json()
    assert d["stats_locked"] is False and Decimal(d["stats"]["return_total"]) == Decimal("12.5")
    assert client.get("/api/v1/my/risk-disclosure", headers=hm).json()["required"] is False

    # 再打开 → 未勾选的又锁上
    assert client.put("/api/v1/platform/settings/member_signal.require_risk_ack", json={"value": True}, headers=ha).status_code == 200
    assert client.get(f"/api/v1/catalog/signals/{sig['id']}", headers=hm).json()["stats_locked"] is True
    # 会员改不了平台参数
    assert client.put("/api/v1/platform/settings/member_signal.require_risk_ack", json={"value": False}, headers=hm).status_code == 403


def test_member_share_pct_capped_by_setting(client):
    ha, hl, hm, b, ta, sig = _setup(client, "rdcap")
    # 先给本租户开一个接入实例（会员上架绑定 master 的前提）
    r = client.post(
        "/api/v1/platform/connections",
        json={
            "name": "实例 M-CAP",
            "kind": "mt5",
            "tenant_id": ta["id"],
            "broker_id": b["id"],
            "master_account": "M-CAP",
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
            "name": "会员信号",
            "broker_id": b["id"],
            "master_account": "M-CAP",
            "pamm_url": "https://pamm.ecmarkets.com/cap",
            "summary": "趋势跟随策略",
        },
        headers=hm,
    )
    assert r.status_code == 200, r.text
    mid = r.json()["id"]
    assert r.json()["owner_kind"] == "member" and Decimal(r.json()["platform_share_pct"]) == Decimal("0")
    # 会员接口不能自设分成比例（白名单外字段 → 422）
    assert client.patch(f"/api/v1/my/signals/{mid}", json={"platform_share_pct": "10"}, headers=hm).status_code == 422

    # 超管设 60 > 默认上限 50 → 422；等于上限通过
    r = client.patch(f"/api/v1/platform/signals/{mid}", json={"platform_share_pct": "60"}, headers=ha)
    assert r.status_code == 422 and "上限 50" in r.json()["detail"]
    r = client.patch(f"/api/v1/platform/signals/{mid}", json={"platform_share_pct": "50"}, headers=ha)
    assert r.status_code == 200 and Decimal(r.json()["platform_share_pct"]) == Decimal("50")

    # 调低上限立即生效
    assert client.put("/api/v1/platform/settings/member_signal.max_share_pct", json={"value": 30}, headers=ha).status_code == 200
    r = client.patch(f"/api/v1/platform/signals/{mid}", json={"platform_share_pct": "40"}, headers=ha)
    assert r.status_code == 422 and "上限 30" in r.json()["detail"]
    assert client.patch(f"/api/v1/platform/signals/{mid}", json={"platform_share_pct": "30"}, headers=ha).status_code == 200

    # 平台自营信号不受会员上限约束
    r = client.patch(f"/api/v1/platform/signals/{sig['id']}", json={"platform_share_pct": "80"}, headers=ha)
    assert r.status_code == 200 and Decimal(r.json()["platform_share_pct"]) == Decimal("80")
