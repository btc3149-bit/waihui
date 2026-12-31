"""初始化：建表并创建平台超管。用法：python -m app.seed（在 backend 目录下）。

- 超管不存在时用 ADMIN_PASSWORD 创建；非开发环境必须显式设置且满足密码强度，
  开发环境未设时用默认口令（仅开发用：admin-change-me）
- 已存在时默认不动密码（容器重启安全）；只有显式 ADMIN_RESET_PASSWORD=1 且同时给了
  ADMIN_PASSWORD 才重置（同样校验强度，不会静默重置成默认口令）
"""
import os

from sqlalchemy import select

from .config import settings
from .database import AdminSessionLocal, Base, engine_admin
from .models import User
from .security import hash_password, validate_password_strength

_DEV_ENVS = ("dev", "development", "local", "test")
_DEFAULT_DEV_PASSWORD = "admin-change-me"


def _resolve_admin_password(explicit: str | None, is_dev: bool) -> str | None:
    """解析超管口令：显式提供则校验强度；开发环境未提供回落默认口令；非开发环境未提供返回 None。"""
    if explicit:
        try:
            validate_password_strength(explicit)
        except ValueError as exc:
            raise SystemExit(f"[seed] ADMIN_PASSWORD 不合规：{exc}") from exc
        return explicit
    return _DEFAULT_DEV_PASSWORD if is_dev else None


def seed() -> None:
    Base.metadata.create_all(engine_admin)
    username = os.environ.get("ADMIN_USERNAME", "admin")
    explicit_password = os.environ.get("ADMIN_PASSWORD")
    reset_password = os.environ.get("ADMIN_RESET_PASSWORD") == "1"
    is_dev = settings.env in _DEV_ENVS
    password = _resolve_admin_password(explicit_password, is_dev)
    db = AdminSessionLocal()
    try:
        existing = db.scalar(select(User).where(User.username == username))
        if existing is None:
            if password is None:
                raise SystemExit("[seed] 非开发环境首次创建超管必须设置 ADMIN_PASSWORD（且含字母与数字、至少 8 位）")
            db.add(
                User(
                    role="super_admin",
                    username=username,
                    password_hash=hash_password(password),
                    display_name="平台超管",
                )
            )
            db.commit()
            print(f"已创建平台超管：{username}")
        elif reset_password:
            if password is None:
                raise SystemExit("[seed] ADMIN_RESET_PASSWORD=1 时必须同时设置 ADMIN_PASSWORD")
            existing.password_hash = hash_password(password)
            db.commit()
            print(f"已重置平台超管密码：{username}")
        else:
            print(f"平台超管已存在：{username}")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
