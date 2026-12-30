"""账号安全：自助改密码、管理员重置密码、密码强度规则。"""
import pytest

from .conftest import admin_headers, create_member, create_tenant, login


def _setup_tenant(client, code: str, leader: str):
    ah = admin_headers(client)
    tenant = create_tenant(client, ah, code, leader, password="Leader123")
    lh = login(client, leader, "Leader123")
    member = create_member(client, lh, f"{code}_m1", parent_node_id=tenant["leader_node_id"])
    return ah, tenant, lh, member


def test_change_password_success_and_audit(client):
    _, tenant, lh, _ = _setup_tenant(client, "cpwa", "leader_cpwa")
    r = client.post(
        "/api/v1/auth/change-password",
        json={"old_password": "Leader123", "new_password": "NewPass456"},
        headers=lh,
    )
    assert r.status_code == 200, r.text
    assert client.post("/api/v1/auth/login", json={"username": "leader_cpwa", "password": "Leader123"}).status_code == 401
    login(client, "leader_cpwa", "NewPass456")
    logs = client.get("/api/v1/audit-logs", params={"action": "auth.change_password"}, headers=login(client, "leader_cpwa", "NewPass456")).json()
    assert any(log["action"] == "auth.change_password" for log in logs)


def test_change_password_wrong_old_password(client):
    _, _, lh, _ = _setup_tenant(client, "cpwb", "leader_cpwb")
    r = client.post(
        "/api/v1/auth/change-password",
        json={"old_password": "WrongOld1", "new_password": "NewPass456"},
        headers=lh,
    )
    assert r.status_code == 400
    assert "原密码" in r.json()["detail"]
    login(client, "leader_cpwb", "Leader123")


@pytest.mark.parametrize("new_password", ["Ab1", "abcdefgh", "12345678", "short1", ""])
def test_change_password_rejects_weak_password(client, new_password):
    _, _, lh, _ = _setup_tenant(client, "cpwc", "leader_cpwc")
    r = client.post(
        "/api/v1/auth/change-password",
        json={"old_password": "Leader123", "new_password": new_password},
        headers=lh,
    )
    if not new_password:
        assert r.status_code == 422
    else:
        assert r.status_code == 400
    login(client, "leader_cpwc", "Leader123")


def test_change_password_rejects_same_password(client):
    _, _, lh, _ = _setup_tenant(client, "cpwd", "leader_cpwd")
    r = client.post(
        "/api/v1/auth/change-password",
        json={"old_password": "Leader123", "new_password": "Leader123"},
        headers=lh,
    )
    assert r.status_code == 400


def test_change_password_requires_login(client):
    r = client.post(
        "/api/v1/auth/change-password",
        json={"old_password": "Leader123", "new_password": "NewPass456"},
    )
    assert r.status_code == 401


def test_super_admin_can_reset_any_tenant_user(client):
    ah, tenant, _, member = _setup_tenant(client, "rsta", "leader_rsta")
    r = client.put(
        f"/api/v1/tenants/{tenant['id']}/users/{member['user_id']}/reset-password",
        json={"new_password": "ResetPass789"},
        headers=ah,
    )
    assert r.status_code == 200, r.text
    assert client.post("/api/v1/auth/login", json={"username": "rsta_m1", "password": "member-pass1"}).status_code == 401
    login(client, "rsta_m1", "ResetPass789")
    logs = client.get(
        "/api/v1/platform/audit-logs",
        params={"tenant_id": tenant["id"], "action": "user.reset_password"},
        headers=ah,
    ).json()
    assert any(log["action"] == "user.reset_password" and "rsta_m1" in log["detail"] for log in logs)


def test_tenant_leader_can_reset_own_member(client):
    _, tenant, lh, member = _setup_tenant(client, "rstb", "leader_rstb")
    r = client.put(
        f"/api/v1/tenants/{tenant['id']}/users/{member['user_id']}/reset-password",
        json={"new_password": "ResetPass321"},
        headers=lh,
    )
    assert r.status_code == 200, r.text
    login(client, "rstb_m1", "ResetPass321")


def test_tenant_leader_cannot_reset_cross_tenant(client):
    _, tenant_a, lh_a, member_a = _setup_tenant(client, "rstc", "leader_rstc")
    _, tenant_b, _, member_b = _setup_tenant(client, "rstd", "leader_rstd")
    # 指向另一租户的路径：404
    r = client.put(
        f"/api/v1/tenants/{tenant_b['id']}/users/{member_b['user_id']}/reset-password",
        json={"new_password": "ResetPass999"},
        headers=lh_a,
    )
    assert r.status_code == 404
    # 本租户路径 + 他租户 user_id：404
    r = client.put(
        f"/api/v1/tenants/{tenant_a['id']}/users/{member_b['user_id']}/reset-password",
        json={"new_password": "ResetPass999"},
        headers=lh_a,
    )
    assert r.status_code == 404
    login(client, "rstd_m1", "member-pass1")


def test_tenant_leader_cannot_reset_leader(client):
    _, tenant, lh, _ = _setup_tenant(client, "rste", "leader_rste")
    r = client.put(
        f"/api/v1/tenants/{tenant['id']}/users/{tenant['leader_user_id']}/reset-password",
        json={"new_password": "ResetPass999"},
        headers=lh,
    )
    assert r.status_code == 403


def test_promoter_cannot_reset_password(client):
    _, tenant, _, _ = _setup_tenant(client, "rstf", "leader_rstf")
    ph = login(client, "rstf_m1", "member-pass1")
    r = client.put(
        f"/api/v1/tenants/{tenant['id']}/users/{tenant['leader_user_id']}/reset-password",
        json={"new_password": "ResetPass999"},
        headers=ph,
    )
    assert r.status_code == 403


def test_reset_password_validation_and_missing_user(client):
    ah, tenant, _, member = _setup_tenant(client, "rstg", "leader_rstg")
    base = f"/api/v1/tenants/{tenant['id']}/users/{member['user_id']}/reset-password"
    assert client.put(base, json={"new_password": "weakpass"}, headers=ah).status_code == 400
    assert client.put(base, json={"new_password": "short1"}, headers=ah).status_code == 400
    assert (
        client.put(
            f"/api/v1/tenants/{tenant['id']}/users/999999/reset-password",
            json={"new_password": "ResetPass999"},
            headers=ah,
        ).status_code
        == 404
    )
    assert client.put(base, json={"new_password": "ResetPass999"}).status_code == 401
    login(client, "rstg_m1", "member-pass1")


def test_list_tenant_users_permissions(client):
    ah, tenant_a, lh_a, member_a = _setup_tenant(client, "lsth", "leader_lsth")
    _, tenant_b, _, _ = _setup_tenant(client, "lsti", "leader_lsti")
    r = client.get(f"/api/v1/tenants/{tenant_a['id']}/users", headers=ah)
    assert r.status_code == 200
    assert {u["username"] for u in r.json()} == {"leader_lsth", "lsth_m1"}
    assert client.get(f"/api/v1/tenants/{tenant_a['id']}/users", headers=lh_a).status_code == 200
    assert client.get(f"/api/v1/tenants/{tenant_b['id']}/users", headers=lh_a).status_code == 404
    ph = login(client, "lsth_m1", "member-pass1")
    assert client.get(f"/api/v1/tenants/{tenant_a['id']}/users", headers=ph).status_code == 403
    assert member_a["user_id"]


def test_member_tree_exposes_user_id(client):
    _, tenant, lh, member = _setup_tenant(client, "tree", "leader_tree")
    tree = client.get("/api/v1/members/tree", headers=lh).json()

    def walk(nodes):
        for n in nodes:
            yield n
            yield from walk(n.get("children") or [])

    ids = {node["user_id"]: node["username"] for node in walk(tree)}
    assert ids.get(tenant["leader_user_id"]) == "leader_tree"
    assert ids.get(member["user_id"]) == "tree_m1"
