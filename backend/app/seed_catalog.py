"""初始化平台接入目录（券商 / 交易所）示例条目。用法：cd backend && python -m app.seed_catalog。

幂等：按 code 判重，已存在的不覆盖（后台改动不会被重启冲掉）。
这些只是初始目录，超管可在「接入管理」页随时增删改。
"""
from sqlalchemy import select

from .database import AdminSessionLocal, Base, engine_admin
from .models import Broker, Exchange

DEFAULT_BROKERS = [
    {
        "code": "ecmarkets",
        "name": "EC Markets",
        "website": "https://www.ecmarkets.com",
        "access_modes": ["mt5", "csv"],
        "is_partner": True,
        "description": "首批对接券商。MT5 只读账户接入（connector）/ CSV 导入。",
        "sort_order": 10,
    },
    {
        "code": "dooprime",
        "name": "德普 Doo Prime",
        "website": "https://www.dooprime.com",
        "access_modes": ["mt5", "pamm_api", "csv"],
        "is_partner": True,
        "description": "首批对接券商。MT5 只读账户接入；PAMM/跟单分享链接跳转；CSV 导入。",
        "sort_order": 20,
    },
    {
        "code": "zfx",
        "name": "山海证券 ZFX",
        "website": "https://www.zfx.com",
        "access_modes": ["mt5", "csv"],
        "is_partner": True,
        "description": "首批对接券商。MT5 只读账户接入 / MAM 多账户管理；CSV 导入。",
        "sort_order": 30,
    },
]

DEFAULT_EXCHANGES = [
    {
        "code": "binance",
        "name": "Binance 币安",
        "website": "https://www.binance.com",
        "payout_chains": ["TRC20", "ERC20", "BEP20"],
        "description": "已对接交易所提币 API（exchange 通道）；支持 TRC20 / ERC20 / BEP20 USDT 打款。",
        "sort_order": 10,
    },
]


def seed_catalog() -> None:
    Base.metadata.create_all(engine_admin)
    db = AdminSessionLocal()
    try:
        created_b = created_e = 0
        for item in DEFAULT_BROKERS:
            if db.scalar(select(Broker.id).where(Broker.code == item["code"])) is None:
                db.add(Broker(**item))
                created_b += 1
        for item in DEFAULT_EXCHANGES:
            if db.scalar(select(Exchange.id).where(Exchange.code == item["code"])) is None:
                db.add(Exchange(**item))
                created_e += 1
        db.commit()
        print(f"[seed_catalog] 券商新增 {created_b} 条，交易所新增 {created_e} 条")
    finally:
        db.close()


if __name__ == "__main__":
    seed_catalog()
