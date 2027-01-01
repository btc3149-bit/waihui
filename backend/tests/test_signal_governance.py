"""信号广场治理（P1 第三批）：实名认证、修订留证、举报处置、评价门槛、平台参数。

覆盖：
1. 实名：未实名提交审核 400；提交→pending（只回掩码，不回明文）→ 超管通过 → verified → 可提交；
   审核中/已认证重复提交 409；驳回必须写原因、驳回后可重新提交；会员不能调审核接口；
2. 实名落库：Fernet 密文可解回明文、掩码列脱敏；RLS 挡「会员会话写 verified」（INSERT + UPDATE）；
   租户间 SELECT 互不可见；
3. 修订：草稿 patch 写 `signal_revisions`（changed_fields + 旧值/新值 diff），无变化不写、版本不变；
   越权 404；超管可读；forex_app 不能 UPDATE（append-only）；
4. 举报：成员举报 → 超管处置（dismiss / warn 打 flags / offline 下架 + signal_reviews 留证）；
   重复举报 409、不能举报自己的信号 400、未上架 404、会员不能调处置接口 403；
   RLS 会员只能建 status=open，租户间举报互不可见；
5. 评价：无本租户结算流水 403（跨租户隔离由 RLS 保证）；有流水可评（重复提交=更新）；
   公开汇总 avg/count 且不含 user_id/tenant_id；广场列表/详情带 rating；越界 422；未上架 404；
6. 平台参数：默认值可见；未知 key / 类型错 422；`member_signal.enabled=false` → 会员写入 403；
   `signal_guard.extra_terms` 追加词生效；`require_verification=false` 放开实名门槛；
   RLS 租户会话只能读不能写。
"""
from decimal import Decimal

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from app.database import AdminSessionLocal, SessionLocal, rls_enabled
from app.models import (
    MemberNode,
    MemberVerification,
    PlatformSetting,
    Settlement,
    SettlementItem,
    SignalRating,
    SignalReport,
    SignalReview,
    SignalRevision,
)
from app.payouts.crypto import decrypt_secret

from .conftest import ack_disclosure, admin_headers, create_member, create_tenant, login

BROKER = {"name": "EC Markets", "code": "ecmarkets", "website": "https://www.ecmarkets.com", "access_modes": ["mt5", "csv"]}


def _setup(client, code="gov"):
    ha = admin_headers(client)
    b = client.post("/api/v1/platform/brokers", json=BROKER, headers=ha).json()
    ta = create_tenant(client, ha, f"{code}-a", f"{code}_leader")
    hl = login(client, f"{code}_leader", "leader-pass1")
    create_member(client, hl, f"{code}_m1")
    create_member(client, hl, f"{code}_m2")
    hm1 = login(client, f"{code}_m1", "member-pass1")
    hm2 = login(client, f"{code}_m2", "member-pass1")
    tb = create_tenant(client, ha, f"{code}-b", f"{code}_bleader")
    hb = login(client, f"{code}_bleader", "leader-pass1")
    for h in (hl, hm1, hm2, hb):
        ack_disclosure(client, h)
    return ha, hl, hm1, hm2, hb, b, ta, tb


def _conn(client, ha, tenant_id, broker_id, master):
    r = client.post(
        "/api/v1/platform/connections",
        json={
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
        },
        headers=ha,
    )
    assert r.status_code == 200, r.text


def _verify(client, ha, headers, name="张三", id_no="110101199001011234"):
    r = client.post("/api/v1/my/verification", json={"real_name": name, "id_no": id_no}, headers=headers)
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/platform/verifications/{r.json()['id']}/review", json={"action": "approve"}, headers=ha)
    assert r.status_code == 200, r.text


def _draft(client, headers, b, name="会员信号", master="M-G1", **extra):
    body = {
        "name": name,
        "broker_id": b["id"],
        "master_account": master,
        "pamm_url": "https://pamm.ecmarkets.com/gov",
        "summary": "趋势跟随策略",
        **extra,
    }
    r = client.post("/api/v1/my/signals", json=body, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def _publish_member_signal(client, ha, headers, b, tenant_id, master="M-G1", name="会员信号"):
    _conn(client, ha, tenant_id, b["id"], master)
    _verify(client, ha, headers)
    s = _draft(client, headers, b, name=name, master=master)
    assert client.post(f"/api/v1/my/signals/{s['id']}/submit", headers=headers).status_code == 200
    r = client.post(f"/api/v1/platform/signals/{s['id']}/review", json={"action": "approve"}, headers=ha)
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- 1. 实名流程 + 提交门槛


def test_verification_flow_and_submit_gate(client):
    ha, _hl, hm1, hm2, _hb, b, ta, _tb = _setup(client, "gv")
    _conn(client, ha, ta["id"], b["id"], "M-V1")
    s = _draft(client, hm1, b, master="M-V1")
    sid = s["id"]

    # 未实名 → 提交审核 400
    r = client.post(f"/api/v1/my/signals/{sid}/submit", headers=hm1)
    assert r.status_code == 400 and "实名" in r.json()["detail"], r.text

    # 初始状态 none
    mv = client.get("/api/v1/my/verification", headers=hm1).json()
    assert mv["status"] == "none" and mv["real_name_masked"] == "" and mv["id_no_masked"] == ""

    # 证件号格式非法 → 422
    assert client.post("/api/v1/my/verification", json={"real_name": "张三", "id_no": "12345"}, headers=hm1).status_code == 422
    assert (
        client.post(
            "/api/v1/my/verification", json={"real_name": "张三", "id_no": "110101199013011234"}, headers=hm1
        ).status_code
        == 422
    )

    # 提交 → pending，只回掩码
    r = client.post("/api/v1/my/verification", json={"real_name": "张三", "id_no": "110101199001011234"}, headers=hm1)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["status"] == "pending" and j["real_name_masked"] == "张*" and j["id_no_masked"] == "1101**********1234"
    assert "110101199001011234" not in r.text
    vid = j["id"]

    # 审核中重复提交 → 409
    r = client.post("/api/v1/my/verification", json={"real_name": "张三", "id_no": "110101199001011234"}, headers=hm1)
    assert r.status_code == 409 and "审核中" in r.json()["detail"], r.text

    # 队列权限：未登录 401 / 会员 403 / 超管可见（带 username，不含明文）
    assert client.get("/api/v1/platform/verifications").status_code == 401
    assert client.get("/api/v1/platform/verifications", headers=hm1).status_code == 403
    q = client.get("/api/v1/platform/verifications", headers=ha)
    assert q.status_code == 200, q.text
    rows = q.json()
    assert [x["id"] for x in rows] == [vid]
    assert rows[0]["username"] == "gv_m1" and rows[0]["tenant_id"] == ta["id"] and rows[0]["status"] == "pending"
    assert "110101199001011234" not in q.text and "张三" not in q.text
    assert client.get("/api/v1/platform/verifications?status=all", headers=ha).status_code == 200
    assert client.get("/api/v1/platform/verifications?status=bogus", headers=ha).status_code == 422

    # 会员自己审自己 → 403
    assert (
        client.post(f"/api/v1/platform/verifications/{vid}/review", json={"action": "approve"}, headers=hm1).status_code
        == 403
    )
    # 审核不存在的申请 → 404
    assert (
        client.post("/api/v1/platform/verifications/999999/review", json={"action": "approve"}, headers=ha).status_code
        == 404
    )

    # 超管通过 → verified；重复审核 409；已认证再提交 409
    r = client.post(f"/api/v1/platform/verifications/{vid}/review", json={"action": "approve"}, headers=ha)
    assert r.status_code == 200 and r.json()["status"] == "verified" and r.json()["verified_at"]
    assert client.get("/api/v1/my/verification", headers=hm1).json()["status"] == "verified"
    assert (
        client.post(f"/api/v1/platform/verifications/{vid}/review", json={"action": "approve"}, headers=ha).status_code
        == 409
    )
    r = client.post("/api/v1/my/verification", json={"real_name": "张三", "id_no": "110101199001011234"}, headers=hm1)
    assert r.status_code == 409 and "已完成" in r.json()["detail"], r.text

    # 实名通过 → 可以提交审核
    r = client.post(f"/api/v1/my/signals/{sid}/submit", headers=hm1)
    assert r.status_code == 200 and r.json()["review_status"] == "pending", r.text

    # 驳回路径（hm2）：驳回必须写原因；驳回后可改后重新提交 → 再次 pending
    r = client.post("/api/v1/my/verification", json={"real_name": "李四", "id_no": "310101199202022345"}, headers=hm2)
    vid2 = r.json()["id"]
    assert (
        client.post(
            f"/api/v1/platform/verifications/{vid2}/review", json={"action": "reject", "reason": "  "}, headers=ha
        ).status_code
        == 400
    )
    r = client.post(
        f"/api/v1/platform/verifications/{vid2}/review", json={"action": "reject", "reason": "证件号不清晰"}, headers=ha
    )
    assert r.status_code == 200 and r.json()["status"] == "rejected" and r.json()["reject_reason"] == "证件号不清晰"
    assert client.get("/api/v1/my/verification", headers=hm2).json()["status"] == "rejected"
    r = client.post("/api/v1/my/verification", json={"real_name": "李四", "id_no": "310101199202022345"}, headers=hm2)
    assert r.status_code == 200 and r.json()["status"] == "pending" and r.json()["reject_reason"] == ""

    # 审计两条线
    acts = {x["action"] for x in client.get("/api/v1/platform/audit-logs?action=verification", headers=ha).json()}
    assert {"verification.approve", "verification.reject"} <= acts
    tenant_acts = {x["action"] for x in client.get("/api/v1/audit-logs?action=member_verification", headers=_hl).json()}
    assert "member_verification.submit" in tenant_acts


# ---------------------------------------------------------------- 2. 实名：落库密文 + RLS 挡自我认证


def test_verification_encrypted_and_rls(client):
    ha, _hl, hm1, hm2, _hb, b, ta, tb = _setup(client, "gvrls")
    r = client.post("/api/v1/my/verification", json={"real_name": "欧阳锋", "id_no": "110101199001011234"}, headers=hm1)
    assert r.status_code == 200, r.text
    assert r.json()["real_name_masked"] == "欧*锋"
    vid = r.json()["id"]
    me1 = client.get("/api/v1/auth/me", headers=hm1).json()
    me2 = client.get("/api/v1/auth/me", headers=hm2).json()

    # 落库是密文（可解回明文），掩码列是脱敏值
    db = AdminSessionLocal()
    try:
        row = db.get(MemberVerification, vid)
        assert row.real_name_enc != "欧阳锋" and "欧阳锋" not in row.real_name_enc
        assert decrypt_secret(row.real_name_enc) == "欧阳锋"
        assert decrypt_secret(row.id_no_enc) == "110101199001011234"
        assert row.real_name_masked == "欧*锋" and row.id_no_masked == "1101**********1234"
    finally:
        db.close()

    if not rls_enabled():
        pytest.skip("RLS 未启用")

    # 会员会话不能自己写 verified（INSERT 被 WITH CHECK 挡）
    db = SessionLocal()
    try:
        db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(ta["id"])})
        db.add(MemberVerification(tenant_id=ta["id"], user_id=me2["id"], status="verified", real_name_masked="x"))
        with pytest.raises(SQLAlchemyError) as ei:
            db.commit()
        assert "row-level security" in str(ei.value).lower(), str(ei.value)
        db.rollback()
    finally:
        db.close()

    # 也不能把已有 pending 行 UPDATE 成 verified（WITH CHECK 挡）
    db = SessionLocal()
    try:
        db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(ta["id"])})
        with pytest.raises(SQLAlchemyError) as ei:
            db.execute(text("UPDATE member_verifications SET status = 'verified'"))
        assert "row-level security" in str(ei.value).lower(), str(ei.value)
        db.rollback()
    finally:
        db.close()

    # 租户侧 SELECT 隔离：A 看得到自己那行，B 一行都看不到
    db = SessionLocal()
    try:
        db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(ta["id"])})
        rows = db.scalars(select(MemberVerification)).all()
        assert [x.id for x in rows] == [vid] and rows[0].tenant_id == ta["id"]
        db.rollback()
    finally:
        db.close()
    db = SessionLocal()
    try:
        db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(tb["id"])})
        assert db.scalars(select(MemberVerification)).all() == []
        db.rollback()
    finally:
        db.close()
    _ = me1


# ---------------------------------------------------------------- 3. 修订留证


def test_signal_revisions_on_edit(client):
    ha, hl, hm1, hm2, hb, b, ta, _tb = _setup(client, "gtr")
    _conn(client, ha, ta["id"], b["id"], "M-R1")
    s = _draft(client, hm1, b, master="M-R1", name="初版名称")
    sid = s["id"]
    assert client.get(f"/api/v1/my/signals/{sid}/revisions", headers=hm1).json() == []

    # 改两个字段 → 一行修订（changed_fields + 旧值/新值 diff），version 递增
    r = client.patch(f"/api/v1/my/signals/{sid}", json={"name": "改名", "summary": "新简介"}, headers=hm1)
    assert r.status_code == 200, r.text
    revs = client.get(f"/api/v1/my/signals/{sid}/revisions", headers=hm1).json()
    assert len(revs) == 1
    assert revs[0]["changed_fields"] == ["name", "summary"]
    assert revs[0]["diff"]["name"] == {"old": "初版名称", "new": "改名"}
    assert revs[0]["diff"]["summary"]["new"] == "新简介"
    assert revs[0]["version"] == r.json()["version"] and revs[0]["changed_by"] == client.get("/api/v1/auth/me", headers=hm1).json()["id"]

    # 提交相同值（无实质变化）→ 不写修订、版本不变
    r = client.patch(f"/api/v1/my/signals/{sid}", json={"name": "改名"}, headers=hm1)
    assert r.status_code == 200
    assert len(client.get(f"/api/v1/my/signals/{sid}/revisions", headers=hm1).json()) == 1
    assert r.json()["version"] == revs[0]["version"]

    # 再改一次 → 两行（倒序：最新在前）
    assert client.patch(f"/api/v1/my/signals/{sid}", json={"risk_level": "high"}, headers=hm1).status_code == 200
    revs = client.get(f"/api/v1/my/signals/{sid}/revisions", headers=hm1).json()
    assert len(revs) == 2 and revs[0]["changed_fields"] == ["risk_level"]
    assert revs[0]["diff"]["risk_level"] == {"old": "medium", "new": "high"}

    # 越权 404（同租户别人 / 团队长 / 别租户）
    for h in (hm2, hl, hb):
        assert client.get(f"/api/v1/my/signals/{sid}/revisions", headers=h).status_code == 404
    # 未登录 401；超管 /my 403
    assert client.get(f"/api/v1/my/signals/{sid}/revisions").status_code == 401
    assert client.get(f"/api/v1/my/signals/{sid}/revisions", headers=ha).status_code == 403

    # 超管看得到；不存在 404；会员调平台接口 403
    ar = client.get(f"/api/v1/platform/signals/{sid}/revisions", headers=ha)
    assert ar.status_code == 200 and len(ar.json()) == 2
    assert client.get("/api/v1/platform/signals/999999/revisions", headers=ha).status_code == 404
    assert client.get(f"/api/v1/platform/signals/{sid}/revisions", headers=hm1).status_code == 403

    if rls_enabled():
        # append-only：forex_app 没有 UPDATE/DELETE 权限
        db = SessionLocal()
        try:
            db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(ta["id"])})
            with pytest.raises(SQLAlchemyError) as ei:
                db.execute(text("UPDATE signal_revisions SET reason = 'x'"))
            assert "permission denied" in str(ei.value).lower(), str(ei.value)
            db.rollback()
        finally:
            db.close()
        # 租户 B 看不到 A 的修订
        db = SessionLocal()
        try:
            db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(_tb["id"])})
            assert db.scalars(select(SignalRevision)).all() == []
            db.rollback()
        finally:
            db.close()


# ---------------------------------------------------------------- 4. 举报与处置


def test_report_and_admin_handling(client):
    ha, _hl, hm1, hm2, hb, b, ta, tb = _setup(client, "grp")
    p = client.post(
        "/api/v1/platform/signals",
        json={
            "code": "pr1",
            "name": "平台信号",
            "status": "running",
            "broker_id": b["id"],
            "master_account": "M-P1",
            "pamm_url": "https://pamm.ec.com/p1",
        },
        headers=ha,
    )
    assert p.status_code == 200, p.text
    pid = p.json()["id"]
    draft = client.post("/api/v1/platform/signals", json={"code": "pd1", "name": "草稿信号", "status": "draft"}, headers=ha).json()

    # 权限与边界
    assert client.post(f"/api/v1/catalog/signals/{pid}/report", json={"kind": "fraud"}).status_code == 401
    assert client.post(f"/api/v1/catalog/signals/{pid}/report", json={"kind": "fraud"}, headers=ha).status_code == 403
    assert client.post(f"/api/v1/catalog/signals/{draft['id']}/report", json={"kind": "fraud"}, headers=hm2).status_code == 404
    assert client.post("/api/v1/catalog/signals/999999/report", json={"kind": "fraud"}, headers=hm2).status_code == 404
    assert client.post(f"/api/v1/catalog/signals/{pid}/report", json={"kind": "nope"}, headers=hm2).status_code == 422

    # 正常举报 → open；重复举报 409
    r = client.post(f"/api/v1/catalog/signals/{pid}/report", json={"kind": "fraud", "detail": "疑似伪造业绩截图"}, headers=hm2)
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["status"] == "open" and rep["kind"] == "fraud" and rep["detail"] == "疑似伪造业绩截图"
    r = client.post(f"/api/v1/catalog/signals/{pid}/report", json={"kind": "fraud"}, headers=hm2)
    assert r.status_code == 409 and "已举报" in r.json()["detail"], r.text

    # 不能举报自己的信号
    own = _publish_member_signal(client, ha, hm1, b, ta["id"], master="M-OWN", name="自己的信号")
    r = client.post(f"/api/v1/catalog/signals/{own['id']}/report", json={"kind": "spam"}, headers=hm1)
    assert r.status_code == 400 and "自己" in r.json()["detail"], r.text

    # 超管队列（会员 403 / 未登录 401）
    assert client.get("/api/v1/platform/signal-reports").status_code == 401
    assert client.get("/api/v1/platform/signal-reports", headers=hm1).status_code == 403
    q = client.get("/api/v1/platform/signal-reports", headers=ha)
    assert q.status_code == 200, q.text
    rows = q.json()
    assert [x["id"] for x in rows] == [rep["id"]]
    assert rows[0]["signal_code"] == "pr1" and rows[0]["reporter_username"] == "grp_m2" and rows[0]["status"] == "open"
    assert client.get("/api/v1/platform/signal-reports?kind=spam", headers=ha).json() == []
    assert client.get("/api/v1/platform/signal-reports?status=bogus", headers=ha).status_code == 422

    # 会员不能处置；处置不存在 → 404
    assert (
        client.post(
            f"/api/v1/platform/signal-reports/{rep['id']}/handle", json={"action": "dismiss"}, headers=hm2
        ).status_code
        == 403
    )
    assert (
        client.post("/api/v1/platform/signal-reports/999999/handle", json={"action": "dismiss"}, headers=ha).status_code
        == 404
    )

    # dismiss
    r = client.post(f"/api/v1/platform/signal-reports/{rep['id']}/handle", json={"action": "dismiss", "note": "查无实据"}, headers=ha)
    assert r.status_code == 200 and r.json()["status"] == "dismissed" and r.json()["action"] == "dismiss"
    assert r.json()["handled_by"] and r.json()["handled_at"]
    assert (
        client.post(f"/api/v1/platform/signal-reports/{rep['id']}/handle", json={"action": "warn"}, headers=ha).status_code
        == 409
    )

    # warn：信号 flags 打标
    rep2 = client.post(f"/api/v1/catalog/signals/{pid}/report", json={"kind": "misleading", "detail": "夸大宣传"}, headers=hm1).json()
    r = client.post(f"/api/v1/platform/signal-reports/{rep2['id']}/handle", json={"action": "warn", "note": "已警告作者"}, headers=ha)
    assert r.status_code == 200 and r.json()["status"] == "actioned"
    assert "举报警告" in client.get(f"/api/v1/catalog/signals/{pid}", headers=hm2).json()["flags"]
    # dismiss 过的举报人可再举报（dismissed 不算未处置）；这里是 hm1 的新举报，另测 dismissed 状态不允许重复
    assert client.post(f"/api/v1/catalog/signals/{pid}/report", json={"kind": "spam"}, headers=hm2).status_code == 200

    # offline：下架 + 隐藏 + signal_reviews 留证
    rep3 = client.post(f"/api/v1/catalog/signals/{pid}/report", json={"kind": "fraud", "detail": "伪造流水"}, headers=hb).json()
    r = client.post(f"/api/v1/platform/signal-reports/{rep3['id']}/handle", json={"action": "offline", "note": "核实属实"}, headers=ha)
    assert r.status_code == 200 and r.json()["status"] == "actioned" and r.json()["action"] == "offline"
    assert client.get(f"/api/v1/catalog/signals/{pid}", headers=hm2).status_code == 404
    assert all(x["id"] != pid for x in client.get("/api/v1/catalog/signals", headers=hm2).json())
    acts = {x["action"] for x in client.get("/api/v1/platform/audit-logs?action=signal_report", headers=ha).json()}
    assert {"signal_report.dismiss", "signal_report.warn", "signal_report.offline"} <= acts

    db = AdminSessionLocal()
    try:
        rows = db.scalars(select(SignalReview).where(SignalReview.signal_source_id == pid)).all()
        assert any(r.action == "offline" and "举报处置下架" in r.reason for r in rows)
    finally:
        db.close()

    if rls_enabled():
        # 会员会话不能直接建已处置的举报（status 只能 open）
        db = SessionLocal()
        try:
            db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(ta["id"])})
            db.add(SignalReport(tenant_id=ta["id"], signal_source_id=pid, kind="spam", status="actioned"))
            with pytest.raises(SQLAlchemyError) as ei:
                db.commit()
            assert "row-level security" in str(ei.value).lower(), str(ei.value)
            db.rollback()
        finally:
            db.close()
        # 租户会话不能 UPDATE 举报（处置只走超管）
        db = SessionLocal()
        try:
            db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(ta["id"])})
            with pytest.raises(SQLAlchemyError) as ei:
                db.execute(text("UPDATE signal_reports SET status = 'dismissed'"))
            assert "permission denied" in str(ei.value).lower(), str(ei.value)
            db.rollback()
        finally:
            db.close()
        # 举报租户隔离：B 只看到自己那条
        db = SessionLocal()
        try:
            db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(tb["id"])})
            rows = db.scalars(select(SignalReport)).all()
            assert rows and {x.tenant_id for x in rows} == {tb["id"]}
            db.rollback()
        finally:
            db.close()


# ---------------------------------------------------------------- 5. 评价门槛与汇总


def test_rating_requires_flow_and_aggregates(client):
    ha, _hl, hm1, hm2, hb, b, ta, tb = _setup(client, "grt")
    p = client.post(
        "/api/v1/platform/signals",
        json={
            "code": "pra",
            "name": "平台信号A",
            "status": "running",
            "broker_id": b["id"],
            "master_account": "M-PA",
            "pamm_url": "https://pamm.ec.com/pa",
        },
        headers=ha,
    ).json()
    pid = p["id"]
    me1 = client.get("/api/v1/auth/me", headers=hm1).json()
    me2 = client.get("/api/v1/auth/me", headers=hm2).json()

    # 未登录 401；空评价
    assert client.get(f"/api/v1/catalog/signals/{pid}/ratings").status_code == 401
    r = client.get(f"/api/v1/catalog/signals/{pid}/ratings", headers=hm1)
    assert r.status_code == 200 and r.json()["count"] == 0 and r.json()["avg"] == "0.00"

    # 没有本租户结算流水 → 403
    r = client.post(f"/api/v1/catalog/signals/{pid}/rating", json={"score": 5, "comment": "很好"}, headers=hm1)
    assert r.status_code == 403 and "结算流水" in r.json()["detail"], r.text

    # 造租户 A 的匹配流水（券商编码小写 + master 相等）
    db = AdminSessionLocal()
    try:
        node = db.scalar(select(MemberNode).where(MemberNode.tenant_id == ta["id"], MemberNode.user_id == me1["id"]))
        st = Settlement(
            tenant_id=ta["id"], period="2026-01", broker="ecmarkets", master_account="M-PA", source="manual", external_ref="ref-pa-1"
        )
        db.add(st)
        db.flush()
        db.add(
            SettlementItem(
                settlement_id=st.id,
                tenant_id=ta["id"],
                period="2026-01",
                investor_account_no="INV-1",
                member_node_id=node.id,
                net_profit=Decimal("100"),
                performance_fee=Decimal("20"),
            )
        )
        db.commit()
    finally:
        db.close()

    # 有流水 → 可评；重复提交 = 更新（仍一条）
    r = client.post(f"/api/v1/catalog/signals/{pid}/rating", json={"score": 5, "comment": "回撤控制不错"}, headers=hm1)
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/catalog/signals/{pid}/rating", json={"score": 3, "comment": "改了"}, headers=hm1)
    assert r.status_code == 200 and r.json()["score"] == 3 and r.json()["comment"] == "改了"

    # 公开汇总：avg/count + 匿名条目（不含 user_id / tenant_id）
    r = client.get(f"/api/v1/catalog/signals/{pid}/ratings", headers=hm2)
    j = r.json()
    assert j["count"] == 1 and j["avg"] == "3.00"
    assert j["items"][0]["score"] == 3 and j["items"][0]["comment"] == "改了"
    assert "user_id" not in r.text and "tenant_id" not in r.text

    # 广场详情/列表带评分汇总
    assert client.get(f"/api/v1/catalog/signals/{pid}", headers=hm2).json()["rating"] == {"count": 1, "avg": "3.00"}
    lst = client.get("/api/v1/catalog/signals", headers=hm2).json()
    assert [x for x in lst if x["id"] == pid][0]["rating"] == {"count": 1, "avg": "3.00"}

    # 别租户（无流水）不能评 —— 跨租户隔离由 RLS 的 settlements 过滤保证
    assert client.post(f"/api/v1/catalog/signals/{pid}/rating", json={"score": 4}, headers=hb).status_code == 403
    # 分值越界 422；未上架信号 404
    assert client.post(f"/api/v1/catalog/signals/{pid}/rating", json={"score": 6}, headers=hm1).status_code == 422
    draft = client.post("/api/v1/platform/signals", json={"code": "prd", "name": "草稿", "status": "draft"}, headers=ha).json()
    assert client.post(f"/api/v1/catalog/signals/{draft['id']}/rating", json={"score": 5}, headers=hm1).status_code == 404
    # 作者不能评自己的信号
    own = _publish_member_signal(client, ha, hm2, b, ta["id"], master="M-RT", name="hm2 的信号")
    assert client.post(f"/api/v1/catalog/signals/{own['id']}/rating", json={"score": 5}, headers=hm2).status_code == 400

    if rls_enabled():
        # 租户 B 看不到 A 的评价；也不能往 A 的租户塞评价
        db = SessionLocal()
        try:
            db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(tb["id"])})
            assert db.scalars(select(SignalRating)).all() == []
            db.add(SignalRating(tenant_id=ta["id"], signal_source_id=pid, user_id=me2["id"], score=5))
            with pytest.raises(SQLAlchemyError) as ei:
                db.commit()
            assert "row-level security" in str(ei.value).lower(), str(ei.value)
            db.rollback()
        finally:
            db.close()
        db = SessionLocal()
        try:
            db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(ta["id"])})
            rows = db.scalars(select(SignalRating).where(SignalRating.signal_source_id == pid)).all()
            assert [x.score for x in rows] == [3]
            db.rollback()
        finally:
            db.close()


# ---------------------------------------------------------------- 6. 平台参数 + 熔断开关


def test_platform_settings_and_kill_switch(client):
    ha, _hl, hm1, hm2, _hb, b, ta, _tb = _setup(client, "gts")
    r = client.get("/api/v1/platform/settings", headers=ha)
    assert r.status_code == 200, r.text
    by_key = {x["key"]: x for x in r.json()}
    assert set(by_key) == {
        "member_signal.enabled",
        "member_signal.require_verification",
        "member_signal.max_share_pct",
        "member_signal.require_risk_ack",
        "signal_guard.extra_terms",
    }
    assert by_key["member_signal.enabled"]["value"] is True and by_key["member_signal.enabled"]["is_default"] is True
    assert client.get("/api/v1/platform/settings", headers=hm1).status_code == 403
    assert client.get("/api/v1/platform/settings").status_code == 401

    # 未知 key / 类型错 / 越界 → 422
    assert client.put("/api/v1/platform/settings/bogus.key", json={"value": True}, headers=ha).status_code == 422
    assert client.put("/api/v1/platform/settings/member_signal.enabled", json={"value": "yes"}, headers=ha).status_code == 422
    assert client.put("/api/v1/platform/settings/member_signal.max_share_pct", json={"value": 200}, headers=ha).status_code == 422
    assert client.put("/api/v1/platform/settings/signal_guard.extra_terms", json={"value": "躺赢"}, headers=ha).status_code == 422

    _conn(client, ha, ta["id"], b["id"], "M-S1")
    s = _draft(client, hm1, b, master="M-S1", name="开关测试")
    sid = s["id"]

    # 关总开关（合规熔断 G1）→ 会员写入一律 403，读不受影响
    r = client.put("/api/v1/platform/settings/member_signal.enabled", json={"value": False, "note": "熔断演练"}, headers=ha)
    assert r.status_code == 200 and r.json()["value"] is False
    assert client.post("/api/v1/my/signals", json={"name": "关停期间"}, headers=hm1).status_code == 403
    assert client.patch(f"/api/v1/my/signals/{sid}", json={"name": "改名"}, headers=hm1).status_code == 403
    assert client.post(f"/api/v1/my/signals/{sid}/submit", headers=hm1).status_code == 403
    assert client.get("/api/v1/my/signals", headers=hm1).status_code == 200
    # 超管审阅动作不受会员开关影响（平台侧仍可处置）
    assert client.put("/api/v1/platform/settings/member_signal.enabled", json={"value": True}, headers=ha).status_code == 200
    assert client.patch(f"/api/v1/my/signals/{sid}", json={"name": "关了又开"}, headers=hm1).status_code == 200

    # 追加词库：运营可随时加词（不用发版）
    r = client.put("/api/v1/platform/settings/signal_guard.extra_terms", json={"value": ["躺赢"]}, headers=ha)
    assert r.status_code == 200 and r.json()["value"] == ["躺赢"]
    r = client.post("/api/v1/my/signals", json={"name": "躺赢策略", "summary": "x"}, headers=hm1)
    assert r.status_code == 400 and "违禁词" in r.json()["detail"] and "躺赢" in r.json()["detail"], r.text

    # 关掉实名开关 → 未实名成员也能提交审核
    assert (
        client.put("/api/v1/platform/settings/member_signal.require_verification", json={"value": False}, headers=ha).status_code
        == 200
    )
    r = client.post(f"/api/v1/my/signals/{sid}/submit", headers=hm1)
    assert r.status_code == 200 and r.json()["review_status"] == "pending", r.text
    assert (
        client.put("/api/v1/platform/settings/member_signal.require_verification", json={"value": True}, headers=ha).status_code
        == 200
    )

    acts = {x["action"] for x in client.get("/api/v1/platform/audit-logs?action=setting", headers=ha).json()}
    assert "setting.update" in acts

    if rls_enabled():
        db = SessionLocal()
        try:
            db.execute(text("SELECT set_config('app.tenant_id', :tid, true)"), {"tid": str(ta["id"])})
            # 租户会话能读（开关/词库要给会员端读）
            assert db.get(PlatformSetting, "member_signal.enabled") is not None
            with pytest.raises(SQLAlchemyError) as ei:
                db.execute(text("UPDATE platform_settings SET value = 'false'::json"))
            assert "permission denied" in str(ei.value).lower(), str(ei.value)
            db.rollback()
        finally:
            db.close()
