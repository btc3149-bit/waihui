"""认证路由。

登录防爆破：同一 (用户名, 客户端 IP) 在 LOGIN_LOCK_MINUTES 窗口内失败
达到 LOGIN_MAX_FAILURES 次即锁定，返回 429；登录成功清除计数。
（进程内计数，单 worker 部署足够；多 worker 时每个 worker 独立计数。）
"""
import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_admin_db
from ..deps import audit, get_current_user
from ..models import Tenant, User
from ..schemas import ChangePasswordIn, LoginIn, TokenOut
from ..security import create_access_token, hash_password, validate_password_strength, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])

_login_failures: dict[str, list[float]] = {}
_login_lock = threading.Lock()


def _client_ip(request: Request) -> str:
    """真实客户端 IP。

    走 Cloudflare Tunnel 时 cloudflared 从本机回环连进 uvicorn（对端是 127.0.0.1），
    真实客户端 IP 由 Cloudflare 写在 CF-Connecting-IP 头里；同机反代（Caddy）则写在
    X-Forwarded-For 第一跳。只在对端是回环地址时才采信这些头，避免直连时被伪造。
    """
    host = request.client.host if request.client else ""
    if host in ("127.0.0.1", "::1"):
        cf_ip = (request.headers.get("cf-connecting-ip") or "").strip()
        if cf_ip:
            return cf_ip
        xff = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
        if xff:
            return xff
    return host


def _fail_key(username: str, request: Request) -> str:
    return f"{username.strip().lower()}|{_client_ip(request)}"


def reset_login_limits() -> None:
    """清空登录失败计数（测试用）。"""
    with _login_lock:
        _login_failures.clear()


def _locked_seconds(key: str, now: float) -> int:
    """若已锁定返回剩余秒数，否则 0。同时清理窗口外的旧失败记录。"""
    window = settings.login_lock_minutes * 60
    with _login_lock:
        times = [t for t in _login_failures.get(key, []) if now - t < window]
        if times:
            _login_failures[key] = times
        else:
            _login_failures.pop(key, None)
        if len(times) >= settings.login_max_failures:
            return max(1, int(window - (now - times[0])))
        return 0


_LOGIN_FAILURES_MAX_KEYS = 10_000  # 防随机用户名刷爆内存：超过上限先清过期键，仍超限则丢最早插入的键


def _record_failure(key: str, now: float) -> None:
    with _login_lock:
        if key not in _login_failures and len(_login_failures) >= _LOGIN_FAILURES_MAX_KEYS:
            window = settings.login_lock_minutes * 60
            stale = [k for k, ts in _login_failures.items() if not ts or now - ts[-1] >= window]
            for k in stale:
                _login_failures.pop(k, None)
            while len(_login_failures) >= _LOGIN_FAILURES_MAX_KEYS:
                _login_failures.pop(next(iter(_login_failures)))
        _login_failures.setdefault(key, []).append(now)


def _clear_failures(key: str) -> None:
    with _login_lock:
        _login_failures.pop(key, None)


# 登录还没确定租户，查 users 用超管会话（绕过 RLS）
@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_admin_db)):
    key = _fail_key(body.username, request)
    now = time.time()
    remaining = _locked_seconds(key, now)
    if remaining > 0:
        minutes = max(1, remaining // 60 + (1 if remaining % 60 else 0))
        raise HTTPException(status_code=429, detail=f"登录尝试过多，请 {minutes} 分钟后再试")

    user = db.scalar(select(User).where(User.username == body.username))
    if not user or not verify_password(body.password, user.password_hash):
        _record_failure(key, now)
        raise HTTPException(status_code=401, detail="账号或密码错误")
    if user.status != "active":
        raise HTTPException(status_code=403, detail="账号已停用")
    if user.tenant_id is not None:
        tenant = db.get(Tenant, user.tenant_id)
        if not tenant or tenant.status != "active":
            raise HTTPException(status_code=403, detail="租户已停用")
    _clear_failures(key)
    return TokenOut(
        access_token=create_access_token(user),
        role=user.role,
        tenant_id=user.tenant_id,
        user_id=user.id,
        display_name=user.display_name,
    )


@router.post("/change-password")
def change_password(
    body: ChangePasswordIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_admin_db),
):
    if not verify_password(body.old_password, user.password_hash):
        raise HTTPException(status_code=400, detail="原密码错误")
    try:
        validate_password_strength(body.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if verify_password(body.new_password, user.password_hash):
        raise HTTPException(status_code=400, detail="新密码不能与原密码相同")
    user.password_hash = hash_password(body.new_password)
    audit(db, user.tenant_id, user.id, "auth.change_password", f"username={user.username}")
    db.commit()
    return {"status": "ok"}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "username": user.username,
        "role": user.role,
        "tenant_id": user.tenant_id,
        "display_name": user.display_name,
    }
