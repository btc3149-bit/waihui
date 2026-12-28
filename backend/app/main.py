"""应用入口：EA 盈利分成 · 团队计酬 SaaS API（一期 MVP）。"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .database import Base, engine_admin
from .routers import audit, auth, connector, ledger, members, pamm_connector, payouts, platform, settlements, tenants

FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine_admin)
    yield


app = FastAPI(title="EA 盈利分成 · 团队计酬 SaaS API", version="0.1.0", lifespan=lifespan)

api = APIRouter(prefix="/api/v1")
for _router in (
    auth.router,
    tenants.router,
    members.router,
    settlements.router,
    connector.router,
    ledger.router,
    payouts.router,
    platform.router,
    pamm_connector.router,
    audit.router,
):
    api.include_router(_router)
app.include_router(api)


@app.get("/health")
def health():
    return {"status": "ok"}


# 前端构建产物（frontend/dist）存在时由后端直接托管；开发时也可用 `npm run dev` 走代理。
if (FRONTEND_DIST / "index.html").is_file():
    if (FRONTEND_DIST / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    _dist_root = FRONTEND_DIST.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        candidate = (_dist_root / full_path).resolve()
        if full_path and candidate.is_file() and _dist_root in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(_dist_root / "index.html")
