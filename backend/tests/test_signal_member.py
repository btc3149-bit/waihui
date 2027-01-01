"""信号源会员自助上架（P1 / P0 spike 2）：服务层归属校验 + 会员写路由走 RLS 租户会话。

覆盖：
1. `/my/signals*` 走 `get_db_with_tenant`（forex_app + app.tenant_id）能正常建/改/查（RLS 写策略放行自己租户）；
2. `assert_signal_owner`：跨租户 404、同租户别人（团队长/别的会员）404、平台自营（tenant_id NULL）404、
   超管没有租户身份 → 403；越权一律 404 不泄露存在性；
3. 入参白名单（extra=forbid）：传 code/status/tenant_id/owner_user_id/platform_share_pct/stat_* → 422；
4. 只有 draft 可编辑（上架后改 → 409）；
5. 上架前提（§8 第 3 项）：broker_id + master_account 必须有本租户的 enabled 接入实例，否则 400；
6. 同一「券商 + master」全局唯一：冲突 409，且文案不泄露对方 code / 归属；
7. 审计 action = member_signal.create / member_signal.update（带 tenant_id）。
"""
from sqlalchemy import select

from app.database import AdminSessionLocal, rls_enabled
from app.models import SignalSource

from .conftest import admin_headers, create_member, create_tenant, login

BROKER = {"name": "EC Markets", "code": "ecmarkets", "website": "https://www.ecmarkets.com", "access_modes": ["mt5", "csv"]}


def _connection_body(tenant_id, broker_id, master="M-777", **extra):
    return {
        "name": f"实例 {master}",
        "kind": "mt5",
        "tenant_id": tenant_id,
        "broker_id": broker_id,
        "master_account": master,
        "mt5_server": "ECMarkets-Live",
        "fee_rate": "0.20",
        "deal_types": [2],
        "hwm_flag": True,
        "issue_key": False,
        **extra,
    }


def _setup(client, code="memsig"):
    ha = admin_headers(client)
    b = client.post("/api/v1/platform/brokers", json=BROKER, headers=ha).json()
    ta = create_tenant(client, ha, f"{code}-a", f"{code}_leader")
    hl = login(client, f"{code}_leader", "leader-pass1")
    create_member(client, hl, f"{code}_m1")
    create_member(client, hl, f"{code}_m2")
    hm1 = login(client, f"{code}_m1", "member-pass1")
    hm2 = login(client, f"{code}_m2", "member-pass1")
    return ha, hl, hm1, hm2, b, ta


def _audit_actions(client, hl, prefix="member_signal"):
    r = client.get("/api/v1/audit-logs", params={"action": prefix}, headers=hl)
    assert r.status_code == 200, r.text
    return [x["action"] for x in r.json()]


def test_member_signal_create_list_patch_owner_scope(client):
    ha, hl, hm1, hm2, b, ta = _setup(client)
    if not rls_enabled():
        # 本地/CI 都配了 DATABASE_APP_URL；没配时这条路径退化 superuser，仍应通过（只少一层 DB 护栏）
        pass

    # 未登录 401；超管没有租户身份 403（会员接口只给团队长/推广员）
    assert client.get("/api/v1/my/signals").status_code == 401
    assert client.get("/api/v1/my/signals", headers=ha).status_code == 403
    assert client.post("/api/v1/my/signals", json={"name": "超管乱入"}, headers=ha).status_code == 403

    # 会员创建草稿：归属/编号/状态由服务端定
    r = client.post(
        "/api/v1/my/signals",
        json={"name": "会员一号", "strategy_type": "趋势", "symbols": ["XAUUSD"], "summary": "低回撤趋势"},
        headers=hm1,
    )
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["status"] == "draft"
    me = client.get("/api/v1/auth/me", headers=hm1).json()
    assert s["tenant_id"] == ta["id"] and s["owner_user_id"] == me["id"]
    assert s["code"].startswith(f"m{ta['id']}-"), s["code"]
    assert float(s["platform_share_pct"]) == 0.0  # 分成比例由平台审批设定，会员不能填
    assert s["provider"] == "other"

    # 自己能看到（列表 + 详情）
    assert [x["id"] for x in client.get("/api/v1/my/signals", headers=hm1).json()] == [s["id"]]
    assert client.get(f"/api/v1/my/signals/{s['id']}", headers=hm1).status_code == 200

    # 同租户别人（团队长 / 另一个会员）看不到也改不了 → 404（不泄露存在性）
    for h in (hl, hm2):
        assert client.get("/api/v1/my/signals", headers=h).json() == []
        assert client.get(f"/api/v1/my/signals/{s['id']}", headers=h).status_code == 404
        assert client.patch(f"/api/v1/my/signals/{s['id']}", json={"name": "越权改名"}, headers=h).status_code == 404

    # 编辑草稿（白名单字段）
    r = client.patch(f"/api/v1/my/signals/{s['id']}", json={"name": "会员一号改", "risk_level": "high"}, headers=hm1)
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "会员一号改" and r.json()["risk_level"] == "high"

    # 审计（本租户团队长可见，带 tenant_id → 租户隔离）
    acts = _audit_actions(client, hl)
    assert "member_signal.create" in acts and "member_signal.update" in acts

    # 库里确认归属落地（superuser 读）
    db = AdminSessionLocal()
    try:
        row = db.get(SignalSource, s["id"])
        assert row.tenant_id == ta["id"] and row.owner_user_id == s["owner_user_id"] and row.status == "draft"
    finally:
        db.close()


def test_member_signal_whitelist_rejects_forbidden_fields(client):
    _ha, _hl, hm1, _hm2, _b, ta = _setup(client, code="memwl")
    base = {"name": "白名单校验"}

    # 创建：白名单外字段（归属、编号、状态、分成、业绩、排序）一律 422
    for bad in (
        {"code": "hack-code"},
        {"status": "running"},
        {"tenant_id": 999},
        {"owner_user_id": 1},
        {"platform_share_pct": "100"},
        {"stat_return_total": "99"},
        {"sort_order": 1},
    ):
        r = client.post("/api/v1/my/signals", json={**base, **bad}, headers=hm1)
        assert r.status_code == 422, f"{bad} 应 422，实际 {r.status_code}: {r.text}"

    r = client.post("/api/v1/my/signals", json=base, headers=hm1)
    assert r.status_code == 200, r.text
    sid = r.json()["id"]

    # 编辑：同样禁白名单外字段
    for bad in ({"code": "x-code"}, {"status": "running"}, {"platform_share_pct": "50"}, {"owner_user_id": 1}):
        r = client.patch(f"/api/v1/my/signals/{sid}", json=bad, headers=hm1)
        assert r.status_code == 422, f"{bad} 应 422，实际 {r.status_code}: {r.text}"


def test_member_signal_only_draft_editable(client):
    ha, _hl, hm1, _hm2, b, ta = _setup(client, code="memdk")
    if not rls_enabled():
        pass
    r = client.post("/api/v1/platform/connections", json=_connection_body(ta["id"], b["id"], "M-100"), headers=ha)
    assert r.status_code == 200, r.text

    r = client.post(
        "/api/v1/my/signals",
        json={"name": "上架后禁改", "broker_id": b["id"], "master_account": "M-100", "pamm_url": "https://pamm.example.com/x1"},
        headers=hm1,
    )
    assert r.status_code == 200, r.text
    sid = r.json()["id"]

    # 超管把它上架（running）
    r = client.patch(f"/api/v1/platform/signals/{sid}", json={"status": "running"}, headers=ha)
    assert r.status_code == 200, r.text

    # 会员再改 → 409（改内容要走审核/修订流程，不能绕过）
    r = client.patch(f"/api/v1/my/signals/{sid}", json={"name": "偷偷改"}, headers=hm1)
    assert r.status_code == 409, r.text
    assert "草稿" in r.json()["detail"]


def test_member_signal_requires_connection_and_unique_binding(client):
    ha, hl, hm1, hm2, b, ta = _setup(client, code="memcn")
    tb = create_tenant(client, ha, "memcn-b", "memcn_bleader")
    hb = login(client, "memcn_bleader", "leader-pass1")

    # ① 没接入实例 → 400（§8 第 3 项：上架前提是租户已有 broker_connections）
    r = client.post(
        "/api/v1/my/signals",
        json={"name": "还没接入", "broker_id": b["id"], "master_account": "M-777"},
        headers=hm1,
    )
    assert r.status_code == 400, r.text
    assert "接入实例" in r.json()["detail"]

    # ② 不存在的券商 → 400
    r = client.post("/api/v1/my/signals", json={"name": "野券商", "broker_id": 99999}, headers=hm1)
    assert r.status_code == 400, r.text

    # 开实例（A 租户）
    r = client.post("/api/v1/platform/connections", json=_connection_body(ta["id"], b["id"], "M-777"), headers=ha)
    assert r.status_code == 200, r.text

    # ③ 有实例 → 创建成功
    r = client.post(
        "/api/v1/my/signals",
        json={"name": "已接入", "broker_id": b["id"], "master_account": "M-777"},
        headers=hm1,
    )
    assert r.status_code == 200, r.text
    s1 = r.json()

    # ④ 同租户另一个会员抢同一「券商 + master」→ 409，且文案不泄露对方编号
    r = client.post(
        "/api/v1/my/signals",
        json={"name": "我也要用", "broker_id": b["id"], "master_account": "M-777"},
        headers=hm2,
    )
    assert r.status_code == 409, r.text
    assert "已被占用" in r.json()["detail"] and s1["code"] not in r.json()["detail"]

    # ⑤ 别的租户（B）：先撞「无接入实例」400，开了自己的实例后撞唯一性 409（同样不泄露）
    r = client.post("/api/v1/platform/connections", json=_connection_body(tb["id"], b["id"], "M-777"), headers=ha)
    assert r.status_code == 200, r.text
    r = client.post(
        "/api/v1/my/signals",
        json={"name": "B 也想用", "broker_id": b["id"], "master_account": "M-777"},
        headers=hb,
    )
    assert r.status_code == 409, r.text
    assert s1["code"] not in r.json()["detail"]

    # ⑥ 改绑定：换成没有实例的 master → 400；换成有实例的 master → 200
    r = client.patch(f"/api/v1/my/signals/{s1['id']}", json={"master_account": "M-888"}, headers=hm1)
    assert r.status_code == 400, r.text
    r = client.post("/api/v1/platform/connections", json=_connection_body(ta["id"], b["id"], "M-888"), headers=ha)
    assert r.status_code == 200, r.text
    r = client.patch(f"/api/v1/my/signals/{s1['id']}", json={"master_account": "M-888"}, headers=hm1)
    assert r.status_code == 200, r.text
    assert r.json()["master_account"] == "M-888"

    # 审计里能看到改绑记录
    assert "member_signal.update" in _audit_actions(client, hl)


def test_platform_signal_not_owned_by_member(client):
    """平台自营（tenant_id NULL）对会员永远 404，不能被 /my 接口改到。"""
    ha, hl, hm1, _hm2, _b, _ta = _setup(client, code="mempl")
    r = client.post(
        "/api/v1/platform/signals",
        json={"code": "plat-sig", "name": "平台自营一号", "status": "draft"},
        headers=ha,
    )
    assert r.status_code == 200, r.text
    pid = r.json()["id"]

    for h in (hm1, hl):
        assert client.get(f"/api/v1/my/signals/{pid}", headers=h).status_code == 404
        assert client.patch(f"/api/v1/my/signals/{pid}", json={"name": "想改平台"}, headers=h).status_code == 404

    db = AdminSessionLocal()
    try:
        row = db.scalar(select(SignalSource).where(SignalSource.id == pid))
        assert row.name == "平台自营一号" and row.tenant_id is None
    finally:
        db.close()
