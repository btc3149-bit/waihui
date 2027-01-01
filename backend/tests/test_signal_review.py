"""信号源会员自助上架 P1：数据模型（审核/展示列 + signal_reviews）+ 审核状态机。

状态机：`draft/none` --submit--> `pending` --approve--> `approved`（status=running，广场可见）
                             `pending` --reject--> `rejected`（仍是 draft，作者可改再提）
         `approved` 后作者可 pause / resume / offline（offline 后不可自行恢复）；
         超管可强制 offline / restore。

覆盖：
1. 提交 → 待审 → 通过 → 广场可见；pending 期间不可编辑、不可重复提交；
2. 提交前置校验（券商+master / PAMM 链接 / 一句话简介 / 本租户接入实例 / **实名认证**）；
3. 驳回必须写原因；被驳回后作者可改草稿并重新提交；驳回文案作者可见；
4. 状态机：未过审不能 pause/resume/offline；过审后 pause→paused（仍在广场）、resume→running、
   offline→下线（广场不可见、直链 404）、offline 后 resume→409；超管 restore / 强制 offline；
5. 权限：会员调审核接口 403；别人家的信号 submit/status → 404；超管调 /my 接口 403；
6. 留痕：signal_reviews（动作/操作人/快照）+ 审计 `member_signal.submit` / `signal.review.*`；
7. 软隐藏 discoverable=false 不进广场列表（直链仍可用）；RLS：signal_reviews 租户只读本租户、
   平台自营审核记录不可见、forex_app 不能写。
"""
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from app.config import settings
from app.database import AdminSessionLocal, SessionLocal, rls_enabled
from app.models import SignalReview, SignalSource

from .conftest import ack_disclosure, admin_headers, create_member, create_tenant, login

BROKER = {"name": "EC Markets", "code": "ecmarkets", "website": "https://www.ecmarkets.com", "access_modes": ["mt5", "csv"]}


def _connection_body(tenant_id, broker_id, master="M-777"):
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
    }


def _setup(client, code="revsig"):
    ha = admin_headers(client)
    b = client.post("/api/v1/platform/brokers", json=BROKER, headers=ha).json()
    ta = create_tenant(client, ha, f"{code}-a", f"{code}_leader")
    hl = login(client, f"{code}_leader", "leader-pass1")
    tb = create_tenant(client, ha, f"{code}-b", f"{code}_bleader")
    hb = login(client, f"{code}_bleader", "leader-pass1")
    create_member(client, hl, f"{code}_m1")
    create_member(client, hl, f"{code}_m2")
    hm1 = login(client, f"{code}_m1", "member-pass1")
    hm2 = login(client, f"{code}_m2", "member-pass1")
    r = client.post("/api/v1/platform/connections", json=_connection_body(ta["id"], b["id"]), headers=ha)
    assert r.status_code == 200, r.text
    _verify(client, ha, hm1)
    _verify(client, ha, hm2)
    for h in (hl, hm1, hm2, hb):
        ack_disclosure(client, h)
    return ha, hl, hm1, hm2, hb, b, ta, tb


def _draft(client, headers, b, name="会员信号一号", master="M-777", **extra):
    body = {
        "name": name,
        "broker_id": b["id"],
        "master_account": master,
        "pamm_url": "https://pamm.ecmarkets.com/share/m1",
        "summary": "低回撤趋势策略",
        **extra,
    }
    r = client.post("/api/v1/my/signals", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _verify(client, ha, headers, name="张三", id_no="110101199001011234"):
    """实名认证（P1 第三批起：提交审核前必须 verified）。"""
    r = client.post("/api/v1/my/verification", json={"real_name": name, "id_no": id_no}, headers=headers)
    assert r.status_code == 200, r.text
    r = client.post(
        f"/api/v1/platform/verifications/{r.json()['id']}/review", json={"action": "approve"}, headers=ha
    )
    assert r.status_code == 200, r.text


def _reviews(signal_id):
    db = AdminSessionLocal()
    try:
        rows = db.scalars(
            select(SignalReview).where(SignalReview.signal_source_id == signal_id).order_by(SignalReview.id)
        ).all()
        return [(r.action, r.actor_user_id, r.reason) for r in rows]
    finally:
        db.close()


def test_submit_approve_publish_flow(client):
    ha, hl, hm1, hm2, _hb, b, _ta, _tb = _setup(client)
    s = _draft(client, hm1, b)
    assert s["review_status"] == "none" and s["status"] == "draft"
    assert s["owner_kind"] == "member" and s["verification_level"] == "L0"
    sid = s["id"]

    # 草稿不进广场
    assert client.get("/api/v1/catalog/signals", headers=hm2).json() == []
    assert client.get(f"/api/v1/catalog/signals/{sid}", headers=hm2).status_code == 404

    # 作者提交 → pending；写 signal_reviews + 审计
    r = client.post(f"/api/v1/my/signals/{sid}/submit", headers=hm1)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["review_status"] == "pending" and j["status"] == "draft" and j["submitted_at"]

    # pending 期间：不可编辑、不可重复提交
    r = client.patch(f"/api/v1/my/signals/{sid}", json={"name": "审核中偷改"}, headers=hm1)
    assert r.status_code == 409, r.text
    assert client.post(f"/api/v1/my/signals/{sid}/submit", headers=hm1).status_code == 409

    # 待审期间仍在广场不可见
    assert client.get("/api/v1/catalog/signals", headers=hm2).json() == []

    # 超额/越权：会员调审核接口 403
    assert client.get("/api/v1/platform/signal-applications", headers=hm1).status_code == 403
    assert client.post(f"/api/v1/platform/signals/{sid}/review", json={"action": "approve"}, headers=hm1).status_code == 403

    # 超管审核队列里能看到（默认 pending）
    q = client.get("/api/v1/platform/signal-applications", headers=ha)
    assert q.status_code == 200, q.text
    rows = q.json()
    assert [x["id"] for x in rows] == [sid]
    assert rows[0]["review_status"] == "pending" and rows[0]["owner_kind"] == "member"
    assert rows[0]["tenant_id"] == j["tenant_id"] and rows[0]["reject_reason"] == ""

    # 超管通过 → approved + running + 广场可见
    r = client.post(f"/api/v1/platform/signals/{sid}/review", json={"action": "approve", "reason": "资料齐全"}, headers=ha)
    assert r.status_code == 200, r.text
    ap = r.json()
    assert ap["review_status"] == "approved" and ap["status"] == "running"
    assert ap["reviewed_by"] and ap["reviewed_at"] and ap["discoverable"] is True

    lst = client.get("/api/v1/catalog/signals", headers=hm2).json()
    assert [x["id"] for x in lst] == [sid]
    assert "platform_share_pct" not in lst[0]  # 分成比例不对成员暴露
    assert lst[0]["verification_level"] == "L0"

    # 重复审核 → 409；队列里 pending 已空
    assert client.post(f"/api/v1/platform/signals/{sid}/review", json={"action": "approve"}, headers=ha).status_code == 409
    assert client.get("/api/v1/platform/signal-applications", headers=ha).json() == []
    assert [x["id"] for x in client.get("/api/v1/platform/signal-applications?review_status=approved", headers=ha).json()] == [sid]

    # 留痕：signal_reviews（submit + approve）+ 审计两条线
    assert [a for a, _u, _r in _reviews(sid)] == ["submit", "approve"]
    assert "member_signal.submit" in {
        x["action"] for x in client.get("/api/v1/audit-logs?action=member_signal", headers=hl).json()
    }
    assert "signal.review.approve" in {
        x["action"] for x in client.get("/api/v1/platform/audit-logs?action=signal.review", headers=ha).json()
    }

    # 作者视角能看到审核结论
    d = client.get(f"/api/v1/my/signals/{sid}", headers=hm1).json()
    assert d["review_status"] == "approved" and d["reject_reason"] == "" and d["version"] >= 2


def test_submit_requires_fields_and_connection(client):
    ha, _hl, hm1, _hm2, hb, b, ta, tb = _setup(client, code="revval")
    # 草稿没绑券商/master → 提交 400
    r = client.post("/api/v1/my/signals", json={"name": "空草稿"}, headers=hm1)
    sid = r.json()["id"]
    r = client.post(f"/api/v1/my/signals/{sid}/submit", headers=hm1)
    assert r.status_code == 400 and "券商" in r.json()["detail"], r.text

    # 绑券商+master 但没 PAMM 链接 → 400
    r = client.post("/api/v1/my/signals", json={"name": "缺链接", "broker_id": b["id"], "master_account": "M-777"}, headers=hm1)
    sid2 = r.json()["id"]
    r = client.post(f"/api/v1/my/signals/{sid2}/submit", headers=hm1)
    assert r.status_code == 400 and "PAMM" in r.json()["detail"], r.text

    # 补了 PAMM 但没一句话简介 → 400
    assert client.patch(f"/api/v1/my/signals/{sid2}", json={"pamm_url": "https://pamm.ecmarkets.com/x"}, headers=hm1).status_code == 200
    r = client.post(f"/api/v1/my/signals/{sid2}/submit", headers=hm1)
    assert r.status_code == 400 and "简介" in r.json()["detail"], r.text

    # 简介补齐 → 提交成功
    assert client.patch(f"/api/v1/my/signals/{sid2}", json={"summary": "补上简介"}, headers=hm1).status_code == 200
    r = client.post(f"/api/v1/my/signals/{sid2}/submit", headers=hm1)
    assert r.status_code == 200 and r.json()["review_status"] == "pending"

    # 别的租户：B 租户没有该 master 的接入实例 → 草稿阶段就 400（不能借 A 的实例）
    r = client.post(
        "/api/v1/my/signals",
        json={"name": "B 借用", "broker_id": b["id"], "master_account": "M-777", "summary": "x"},
        headers=hb,
    )
    assert r.status_code in (400, 409), r.text  # 无实例 400 或 master 已被占用 409，都不允许越过


def test_reject_then_edit_and_resubmit(client):
    ha, _hl, hm1, _hm2, _hb, b, _ta, _tb = _setup(client, code="revrej")
    s = _draft(client, hm1, b, name="待驳回信号")
    sid = s["id"]
    assert client.post(f"/api/v1/my/signals/{sid}/submit", headers=hm1).status_code == 200

    # 驳回不写原因 → 400
    r = client.post(f"/api/v1/platform/signals/{sid}/review", json={"action": "reject", "reason": "  "}, headers=ha)
    assert r.status_code == 400 and "原因" in r.json()["detail"], r.text

    # 驳回带原因 → rejected；仍是 draft（作者可编辑）；广场不可见
    r = client.post(
        f"/api/v1/platform/signals/{sid}/review",
        json={"action": "reject", "reason": "简介含收益承诺，请改写"},
        headers=ha,
    )
    assert r.status_code == 200, r.text
    rej = r.json()
    assert rej["review_status"] == "rejected" and rej["status"] == "draft" and rej["reject_reason"] == "简介含收益承诺，请改写"
    assert client.get("/api/v1/catalog/signals", headers=hm1).json() == []

    # 作者看得到驳回原因，且能改草稿
    d = client.get(f"/api/v1/my/signals/{sid}", headers=hm1).json()
    assert d["review_status"] == "rejected" and "收益承诺" in d["reject_reason"]
    r = client.patch(f"/api/v1/my/signals/{sid}", json={"summary": "趋势跟随，不承诺收益"}, headers=hm1)
    assert r.status_code == 200, r.text

    # 重新提交 → pending（驳回原因清空），队列再次出现
    r = client.post(f"/api/v1/my/signals/{sid}/submit", headers=hm1)
    assert r.status_code == 200 and r.json()["review_status"] == "pending" and r.json()["reject_reason"] == ""
    assert [x["id"] for x in client.get("/api/v1/platform/signal-applications", headers=ha).json()] == [sid]

    # 通过
    assert client.post(f"/api/v1/platform/signals/{sid}/review", json={"action": "approve"}, headers=ha).status_code == 200
    assert [a for a, _u, _r in _reviews(sid)] == ["submit", "reject", "submit", "approve"]


def test_member_status_state_machine(client):
    ha, hl, hm1, hm2, _hb, b, _ta, _tb = _setup(client, code="revsm")
    s = _draft(client, hm1, b, name="状态机信号")
    sid = s["id"]

    # 未过审：pause / resume / offline 一律 409
    for act in ("pause", "resume", "offline"):
        r = client.post(f"/api/v1/my/signals/{sid}/status", json={"action": act}, headers=hm1)
        assert r.status_code == 409, f"{act} 应 409，实际 {r.status_code}: {r.text}"

    # 提交 + 通过
    assert client.post(f"/api/v1/my/signals/{sid}/submit", headers=hm1).status_code == 200
    assert client.post(f"/api/v1/platform/signals/{sid}/review", json={"action": "approve"}, headers=ha).status_code == 200

    # pause → paused（仍在广场可见）；再 pause 409
    r = client.post(f"/api/v1/my/signals/{sid}/status", json={"action": "pause"}, headers=hm1)
    assert r.status_code == 200 and r.json()["status"] == "paused"
    assert [x["id"] for x in client.get("/api/v1/catalog/signals", headers=hm2).json()] == [sid]
    assert client.post(f"/api/v1/my/signals/{sid}/status", json={"action": "pause"}, headers=hm1).status_code == 409

    # resume → running；非 paused 时 resume 409
    r = client.post(f"/api/v1/my/signals/{sid}/status", json={"action": "resume"}, headers=hm1)
    assert r.status_code == 200 and r.json()["status"] == "running"
    assert client.post(f"/api/v1/my/signals/{sid}/status", json={"action": "resume"}, headers=hm1).status_code == 409

    # offline → 下线 + 不进广场 + 直链 404；再 offline 409；resume 409（需重新走审核）
    r = client.post(f"/api/v1/my/signals/{sid}/status", json={"action": "offline"}, headers=hm1)
    assert r.status_code == 200 and r.json()["status"] == "offline" and r.json()["discoverable"] is False
    assert client.get("/api/v1/catalog/signals", headers=hm2).json() == []
    assert client.get(f"/api/v1/catalog/signals/{sid}", headers=hm2).status_code == 404
    assert client.post(f"/api/v1/my/signals/{sid}/status", json={"action": "offline"}, headers=hm1).status_code == 409
    r = client.post(f"/api/v1/my/signals/{sid}/status", json={"action": "resume"}, headers=hm1)
    assert r.status_code == 409 and "重新提交" in r.json()["detail"], r.text

    # 超管 restore → running + 广场恢复
    r = client.post(f"/api/v1/platform/signals/{sid}/restore", headers=ha)
    assert r.status_code == 200 and r.json()["status"] == "running" and r.json()["discoverable"] is True
    assert [x["id"] for x in client.get("/api/v1/catalog/signals", headers=hm2).json()] == [sid]

    # 超管强制 offline → 下线；作者 resume 409
    r = client.post(f"/api/v1/platform/signals/{sid}/offline", headers=ha)
    assert r.status_code == 200 and r.json()["status"] == "offline"
    assert client.get("/api/v1/catalog/signals", headers=hm2).json() == []
    assert client.post(f"/api/v1/my/signals/{sid}/status", json={"action": "resume"}, headers=hm1).status_code == 409

    assert [a for a, _u, _r in _reviews(sid)] == [
        "submit", "approve", "pause", "resume", "offline", "restore", "offline",
    ]
    # 平台审计能看到 review 动作
    acts = {x["action"] for x in client.get("/api/v1/platform/audit-logs?action=signal.review", headers=ha).json()}
    assert {"signal.review.approve", "signal.review.restore", "signal.review.offline"} <= acts


def test_review_permissions_and_ownership(client):
    ha, _hl, hm1, hm2, hb, b, _ta, _tb = _setup(client, code="revperm")
    s = _draft(client, hm1, b, name="权限校验信号")
    sid = s["id"]
    assert client.post(f"/api/v1/my/signals/{sid}/submit", headers=hm1).status_code == 200

    # 同租户别人 / 别租户：submit、status 一律 404（不泄露存在性）
    for h in (hm2, hb):
        assert client.post(f"/api/v1/my/signals/{sid}/submit", headers=h).status_code == 404
        assert client.post(f"/api/v1/my/signals/{sid}/status", json={"action": "pause"}, headers=h).status_code == 404
    # 团队长（同租户非作者）也 404
    _hl2 = _hl
    assert client.post(f"/api/v1/my/signals/{sid}/submit", headers=_hl2).status_code == 404

    # 会员调超管接口 403
    assert client.post(f"/api/v1/platform/signals/{sid}/review", json={"action": "approve"}, headers=hm1).status_code == 403
    assert client.post(f"/api/v1/platform/signals/{sid}/offline", headers=hm1).status_code == 403
    assert client.post(f"/api/v1/platform/signals/{sid}/restore", headers=hm1).status_code == 403
    # 未登录 401
    assert client.get("/api/v1/platform/signal-applications").status_code == 401
    assert client.post(f"/api/v1/my/signals/{sid}/submit").status_code == 401

    # 超管调 /my 接口 403（没有租户身份）
    assert client.post(f"/api/v1/my/signals/{sid}/submit", headers=ha).status_code == 403
    assert client.post(f"/api/v1/my/signals/{sid}/status", json={"action": "offline"}, headers=ha).status_code == 403

    # 审核不存在的信号 → 404；审核平台自营信号（非 pending）→ 409
    assert client.post("/api/v1/platform/signals/99999/review", json={"action": "approve"}, headers=ha).status_code == 404
    p = client.post("/api/v1/platform/signals", json={"code": "plat-x", "name": "平台自营", "status": "draft"}, headers=ha)
    assert p.status_code == 200
    pid = p.json()["id"]
    assert p.json()["owner_kind"] == "platform" and p.json()["review_status"] == "approved"
    assert client.post(f"/api/v1/platform/signals/{pid}/review", json={"action": "approve"}, headers=ha).status_code == 409


def test_discoverable_soft_hide_and_admin_patch(client):
    ha, _hl, hm1, hm2, _hb, b, _ta, _tb = _setup(client, code="revhide")
    s = _draft(client, hm1, b, name="软隐藏信号")
    sid = s["id"]
    assert client.post(f"/api/v1/my/signals/{sid}/submit", headers=hm1).status_code == 200
    assert client.post(f"/api/v1/platform/signals/{sid}/review", json={"action": "approve"}, headers=ha).status_code == 200
    assert [x["id"] for x in client.get("/api/v1/catalog/signals", headers=hm2).json()] == [sid]

    # 超管软隐藏（discoverable=false）：不进广场列表，但直链仍可访问
    r = client.patch(
        f"/api/v1/platform/signals/{sid}",
        json={"discoverable": False, "verification_level": "L2", "ea_declared": "ea", "flags": ["连续观察"]},
        headers=ha,
    )
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["discoverable"] is False and j["verification_level"] == "L2" and j["ea_declared"] == "ea"
    assert j["flags"] == ["连续观察"]
    assert client.get("/api/v1/catalog/signals", headers=hm2).json() == []
    d = client.get(f"/api/v1/catalog/signals/{sid}", headers=hm2)
    assert d.status_code == 200 and d.json()["discoverable"] is False

    # 恢复可见
    assert client.patch(f"/api/v1/platform/signals/{sid}", json={"discoverable": True}, headers=ha).status_code == 200
    assert [x["id"] for x in client.get("/api/v1/catalog/signals", headers=hm2).json()] == [sid]

    # 非法验证等级 → 422
    assert client.patch(f"/api/v1/platform/signals/{sid}", json={"verification_level": "L9"}, headers=ha).status_code == 422


def test_signal_reviews_rls_tenant_scoped(client):
    """signal_reviews：租户会话只能读到本租户的审核记录；平台自营（tenant_id NULL）的不可见；forex_app 不能写。"""
    ha, _hl, hm1, _hm2, hb, b, ta, tb = _setup(client, code="revrls")
    s1 = _draft(client, hm1, b, name="A 租户信号")
    assert client.post(f"/api/v1/my/signals/{s1['id']}/submit", headers=hm1).status_code == 200
    assert client.post(f"/api/v1/platform/signals/{s1['id']}/review", json={"action": "approve"}, headers=ha).status_code == 200

    # 平台自营信号的审核记录（tenant_id NULL）
    p = client.post("/api/v1/platform/signals", json={"code": "plat-rev", "name": "平台信号", "status": "draft"}, headers=ha).json()
    assert client.post(f"/api/v1/platform/signals/{p['id']}/offline", headers=ha).status_code == 200

    if not rls_enabled():
        pytest.skip("RLS 未启用")

    db = AdminSessionLocal()
    try:
        all_rows = db.scalars(select(SignalReview)).all()
        assert {r.tenant_id for r in all_rows} == {ta["id"], None}, {r.tenant_id for r in all_rows}
    finally:
        db.close()

    # 应用角（forex_app + 租户上下文 A）只看得到自己租户的记录
    db = SessionLocal()
    try:
        db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(ta["id"])})
        rows = db.scalars(select(SignalReview)).all()
        assert rows and all(r.tenant_id == ta["id"] for r in rows)
        assert {r.action for r in rows} == {"submit", "approve"}
        db.rollback()
    finally:
        db.close()

    # 租户 B 看不到 A 的记录
    db = SessionLocal()
    try:
        db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(tb["id"])})
        assert db.scalars(select(SignalReview)).all() == []
        db.rollback()
    finally:
        db.close()

    # 未设租户上下文：一条都看不到（app_tenant_matches(NULL) 会把 NULL 行放出来，所以策略里显式挡了）
    db = SessionLocal()
    try:
        assert db.scalars(select(SignalReview)).all() == []
        db.rollback()
    finally:
        db.close()

    # forex_app 只能追加会员侧动作（submit/pause/resume/offline）：伪造 approve 被 RLS 拒；
    # UPDATE/DELETE 无权限（append-only，审核结论只由超管 superuser 写）
    db = SessionLocal()
    try:
        db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(ta["id"])})
        db.add(SignalReview(signal_source_id=s1["id"], tenant_id=ta["id"], action="approve", actor_user_id=None, reason=""))
        with pytest.raises(SQLAlchemyError) as ei:
            db.commit()
        assert ("row-level security" in str(ei.value).lower()) or ("permission denied" in str(ei.value).lower())
        db.rollback()
    finally:
        db.close()

    db = SessionLocal()
    try:
        db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(ta["id"])})
        with pytest.raises(SQLAlchemyError) as ei:
            db.execute(text("UPDATE signal_reviews SET action = 'approve'"))
        assert "permission denied" in str(ei.value).lower(), str(ei.value)
        db.rollback()
    finally:
        db.close()
