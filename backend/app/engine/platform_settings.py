"""平台级参数（`platform_settings` 表）：默认值、读写、白名单校验。

表的 `value` 列是 JSON（可存 bool / 字符串 / 列表 / 对象），表里没有行就走本模块 `DEFAULTS`。
读写都只用**白名单 key**（`KNOWN`），防止把任意 key 写进表里变成事实上的后门配置。

已知 key：

| key | 类型 | 默认 | 说明 |
|---|---|---|---|
| `member_signal.enabled` | bool | `True` | 会员自助上架总开关（合规熔断 G1：一键停掉会员写入） |
| `member_signal.require_verification` | bool | `True` | 提交审核前必须实名（`member_verifications.status='verified'`） |
| `member_signal.max_share_pct` | number | `50` | 会员信号 `platform_share_pct` 上限（超管设比例时的上限） |
| `member_signal.require_risk_ack` | bool | `True` | 未勾选风险揭示书前，广场只给目录级信息（不显示业绩数字/净值曲线/PAMM 链接，G3） |
| `signal_guard.extra_terms` | list[str] | `[]` | 机审词库**追加**词（运营可随时加词，不用发版） |

注意：本模块不做鉴权，路由层必须自己保证写入是超管（`require_super_admin`）。
"""
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import PlatformSetting, utcnow

# key -> (默认值, 类型, 说明)
KNOWN: dict[str, tuple[Any, str, str]] = {
    "member_signal.enabled": (True, "bool", "会员自助上架总开关（关=会员不能新建/编辑/提交/改状态）"),
    "member_signal.require_verification": (True, "bool", "提交审核前必须完成实名认证"),
    "member_signal.max_share_pct": (50, "number", "会员信号 platform_share_pct 上限（0~100）"),
    "member_signal.require_risk_ack": (True, "bool", "未勾选风险揭示书前广场只给目录级信息（G3）"),
    "signal_guard.extra_terms": ([], "list", "文案机审追加违禁词（词表在 engine/signal_guard.py）"),
}

DEFAULTS: dict[str, Any] = {k: v[0] for k, v in KNOWN.items()}


def _coerce(key: str, value: Any) -> Any:
    """按 KNOWN 的类型校验并归一化；不合法直接 ValueError（路由层转 422）。"""
    kind = KNOWN[key][1]
    if kind == "bool":
        if not isinstance(value, bool):
            raise ValueError(f"{key} 必须是布尔值")
        return value
    if kind == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{key} 必须是数字")
        if key == "member_signal.max_share_pct" and not (0 <= value <= 100):
            raise ValueError("member_signal.max_share_pct 必须在 0~100 之间")
        return value
    if kind == "list":
        if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
            raise ValueError(f"{key} 必须是字符串列表")
        if len(value) > 200 or any(len(x) > 40 for x in value):
            raise ValueError(f"{key} 最多 200 条、每条不超过 40 字")
        return [x.strip() for x in value]
    raise ValueError(f"{key} 不是已知参数")


def validate_setting(key: str, value: Any) -> Any:
    """白名单 + 类型校验（路由层写入前调用；未知 key → ValueError）。"""
    if key not in KNOWN:
        raise ValueError(f"未知参数 {key}（可用：{'、'.join(KNOWN)}）")
    return _coerce(key, value)


def get_setting(db: Session, key: str) -> Any:
    """取参数当前值（表里没有行 → 默认值）。未知 key 返回 None。"""
    row = db.get(PlatformSetting, key)
    if row is not None and row.value is not None:
        return row.value
    return DEFAULTS.get(key)


def setting_bool(db: Session, key: str) -> bool:
    return bool(get_setting(db, key))


def set_setting(db: Session, key: str, value: Any, note: str = "", updated_by: int | None = None) -> PlatformSetting:
    """写入/更新参数（调用方负责 commit + 审计）。"""
    value = validate_setting(key, value)
    row = db.get(PlatformSetting, key)
    if row is None:
        row = PlatformSetting(key=key, value=value, note=note[:200], updated_by=updated_by, updated_at=utcnow())
        db.add(row)
    else:
        row.value = value
        if note:
            row.note = note[:200]
        row.updated_by = updated_by
        row.updated_at = utcnow()
    return row


def extra_banned_terms(db: Session) -> list[str]:
    """机审追加词（`signal_guard.extra_terms`）。"""
    value = get_setting(db, "signal_guard.extra_terms")
    return [x for x in (value or []) if isinstance(x, str) and x.strip()]


def list_settings(db: Session) -> list[dict]:
    """超管参数总览：默认值 + 已覆盖值 + 说明（含未落库的默认项，方便后台展示）。"""
    rows = {r.key: r for r in db.scalars(select(PlatformSetting)).all()}
    out: list[dict] = []
    for key, (default, kind, desc) in KNOWN.items():
        row = rows.get(key)
        out.append(
            {
                "key": key,
                "value": row.value if (row is not None and row.value is not None) else default,
                "default": default,
                "is_default": row is None,
                "type": kind,
                "description": desc,
                "note": row.note if row is not None else "",
                "updated_by": row.updated_by if row is not None else None,
                "updated_at": row.updated_at.isoformat() if (row is not None and row.updated_at) else None,
            }
        )
    return out
