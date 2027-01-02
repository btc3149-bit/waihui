"""风险揭示书（P1 第四批，合规缓解 G3）：版本、文本、确认留痕查询与解锁判定。

口径（docs `信号广场-会员自助上架-构建计划.md` §8.1 G3）：

- 登录后首次进信号广场前必须勾选本揭示书；**未勾选只能看目录级信息**
  （名称 / 策略类型 / 风险等级 / 徽章 / 榜单位次），看不到任何业绩数字、净值曲线与 PAMM 链接。
- 每次确认留痕：`user_id + 版本号 + 时间 + IP`（`risk_disclosure_acks` 表，append-only）。
- 文本更新 → 改 `DISCLOSURE_VERSION`，旧确认自动失效（按版本核对）。
- 开关：`platform_settings['member_signal.require_risk_ack']`（默认开）；超管不受限。

本模块只读/写确认记录，不做鉴权（路由层用 `require_tenant_member` / `require_super_admin`）。
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import RiskDisclosureAck, User
from .platform_settings import setting_bool

DISCLOSURE_VERSION = "v2"
DISCLOSURE_TITLE = "信号广场风险揭示书"
DISCLOSURE_SECTIONS: tuple[str, ...] = (
    "本平台仅提供信号（策略）信息展示与分发，不代客理财、不代客下单、不接触或托管任何资金，"
    "页面内容不构成投资建议、招揽或收益承诺。",
    "国家金融管理部门未批准任何机构在境内开展或代理开展外汇按金业务；在境内参与外汇按金交易不受法律保护，"
    "请自行确认所在地法律法规允许后再做任何决定。",
    "历史业绩不代表未来表现。信号源的收益率、回撤、净值曲线等数字来自券商结算单或作者申报，"
    "可能存在滞后、误差或错误，未经平台审计。",
    "跟单交易可能导致本金全部损失；杠杆交易风险更高。请自行评估自身风险承受能力，并承担全部交易结果。",
    "平台不承诺任何收益，不对跟单亏损承担赔付责任；如发现违规宣传（保本、稳赚、荐股、代客理财等），请立即举报。",
    "信号源业绩可能来自不同数据来源（合作券商结算流水、非合作券商账户只读采集、作者导入的历史对账单）。"
    "导入与采集业绩未经平台逐一核验，不构成平台认证；非合作券商环境下产生的业绩与实际跟单执行环境可能存在差异，"
    "跟单请以平台合作券商的实时对账数据为准。",
)

# `_signal_out` 里 stats 子字典的键（锁定态逐项置 None）
STAT_KEYS = (
    "return_total",
    "return_1m",
    "return_3m",
    "return_6m",
    "return_12m",
    "max_drawdown",
    "win_rate",
    "running_days",
    "followers",
    "aum",
)


def current_disclosure() -> dict:
    """当前生效的风险揭示书（版本 + 标题 + 条款）。"""
    return {"version": DISCLOSURE_VERSION, "title": DISCLOSURE_TITLE, "sections": list(DISCLOSURE_SECTIONS)}


def get_ack(db: Session, user: User, version: str | None = None) -> RiskDisclosureAck | None:
    """用户对当前（或指定）版本的确认记录；无 → None。"""
    return db.scalar(
        select(RiskDisclosureAck).where(
            RiskDisclosureAck.user_id == user.id,
            RiskDisclosureAck.version == (version or DISCLOSURE_VERSION),
        )
    )


def has_acked(db: Session, user: User) -> bool:
    return get_ack(db, user) is not None


def disclosure_state(db: Session, user: User) -> dict:
    """`GET /my/risk-disclosure` 的返回：文本 + 是否已确认 + 留痕时间。"""
    row = get_ack(db, user)
    return {
        **current_disclosure(),
        "required": setting_bool(db, "member_signal.require_risk_ack"),
        "acked": row is not None,
        "acked_version": row.version if row else "",
        "acked_at": row.created_at.isoformat() if row and row.created_at else None,
    }


def stats_unlocked(db: Session, user: User) -> bool:
    """该用户此刻能否看到业绩数字 / 净值曲线 / PAMM 链接（G3 闸门）。

    超管不看揭示书；无租户归属（平台侧账号）不拦；开关关闭则全放开；
    其余（团队长 / 推广员）必须已确认当前版本。
    """
    if (getattr(user, "role", "") or "") == "super_admin":
        return True
    if getattr(user, "tenant_id", None) is None:
        return True
    if not setting_bool(db, "member_signal.require_risk_ack"):
        return True
    return has_acked(db, user)


def record_ack(db: Session, user: User, ip: str = "") -> RiskDisclosureAck:
    """写入/复用确认记录（幂等：已确认当前版本直接返回原记录，保留首次时间与 IP）。

    调用方负责 `db.commit()` 与审计。
    """
    row = get_ack(db, user)
    if row is not None:
        return row
    row = RiskDisclosureAck(
        tenant_id=user.tenant_id,
        user_id=user.id,
        version=DISCLOSURE_VERSION,
        ip=(ip or "")[:64],
    )
    db.add(row)
    db.flush()
    return row
