"""PostgreSQL advisory 事务锁：串行化同一租户/周期的资金关键路径。"""
import hashlib

from sqlalchemy import text
from sqlalchemy.orm import Session


def _lock_key(scope: str, *parts) -> int:
    raw = "|".join([scope, *(str(p) for p in parts)]).encode("utf-8")
    return int.from_bytes(hashlib.blake2b(raw, digest_size=8).digest(), "big", signed=True)


def advisory_xact_lock(db: Session, scope: str, *parts) -> None:
    """在当前事务内取 advisory 锁，事务提交/回滚时自动释放。"""
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _lock_key(scope, *parts)})
