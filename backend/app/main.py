"""应用入口：EA 盈利分成 · 团队计酬 SaaS API（一期 MVP）。"""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .database import Base, engine_admin
from .routers import (
    audit,
    auth,
    catalog,
    connections,
    connector,
    disclosure,
    ledger,
    members,
    pamm_connector,
    payouts,
    platform,
    settlements,
    signal_governance,
    signals,
    signals_member,
    tenants,
    verification,
)

FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
# 文档路径：关闭 API 文档时这些路径由 SPA fallback 明确拒绝（否则会回 index.html）
_DOC_PATHS = ("docs", "redoc", "openapi.json")

logger = logging.getLogger("app.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine_admin)
    yield


class BodySizeLimitMiddleware:
    """请求体大小上限（防超大 JSON/CSV 打爆内存）：超限返回 413。

    有 Content-Length 先看头直接拒绝；chunked（无 Content-Length）则边读边计数，
    在缓冲上限以内的请求体后原样重放给下游处理器（本系统接口都是 JSON，无流式上传）。
    """

    def __init__(self, app, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") not in ("POST", "PUT", "PATCH"):
            await self.app(scope, receive, send)
            return
        # 1) 有 Content-Length：超限不必读请求体
        for key, value in scope.get("headers") or []:
            if key == b"content-length":
                try:
                    if int(value) > self.max_bytes:
                        await self._reject(scope, receive, send)
                        return
                except ValueError:
                    pass
        # 2) 缓冲请求体并统计真实字节数（chunked 也受限）
        chunks: list[bytes] = []
        total = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                async def _disconnected():
                    return {"type": "http.disconnect"}

                await self.app(scope, _disconnected, send)
                return
            body = message.get("body", b"")
            if body:
                total += len(body)
                if total > self.max_bytes:
                    await self._reject(scope, receive, send)
                    return
                chunks.append(body)
            if not message.get("more_body", False):
                break
        full_body = b"".join(chunks)
        delivered = False

        async def replay_receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": full_body, "more_body": False}
            return {"type": "http.disconnect"}

        await self.app(scope, replay_receive, send)

    async def _reject(self, scope, receive, send):
        response = JSONResponse(status_code=413, content={"detail": "请求体过大"})
        await response(scope, receive, send)


def _add_security_headers(response, is_api: bool, is_https: bool) -> None:
    """统一补安全响应头（已存在则不覆盖，例如前端/Cloudflare 自带的）。"""

    def _set(key: str, value: str) -> None:
        if key not in response.headers:
            response.headers[key] = value

    _set("X-Content-Type-Options", "nosniff")
    _set("X-Frame-Options", "DENY")
    _set("Referrer-Policy", "no-referrer")
    _set("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
    if is_api:
        # 接口响应含令牌/资金数据，禁止浏览器或中间代理缓存
        _set("Cache-Control", "no-store")
    if is_https:
        _set("Strict-Transport-Security", "max-age=31536000; includeSubDomains")


def build_app() -> FastAPI:
    """构建应用。

    测试可多次调用以验证不同配置（如 API 文档开关）；生产/开发差异全部来自 settings。
    """
    docs_enabled = settings.docs_enabled
    if docs_enabled:
        docs_url, redoc_url, openapi_url = "/docs", "/redoc", "/openapi.json"
    else:
        # 非开发环境默认关闭 API 文档，不公开暴露完整接口清单；确需开启设 DOCS_ENABLED=1
        docs_url = redoc_url = openapi_url = None

    _app = FastAPI(
        title="EA 盈利分成 · 团队计酬 SaaS API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
    )

    # 先加请求体上限（内层）；后加的安全响应头中间件在最外层，413 等响应也会带上安全头
    _app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_body_bytes)

    @_app.middleware("http")
    async def _security_headers(request: Request, call_next):
        response = await call_next(request)
        proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
        _add_security_headers(
            response,
            is_api=request.url.path.startswith("/api/"),
            is_https=(proto == "https" or request.url.scheme == "https"),
        )
        return response

    api = APIRouter(prefix="/api/v1")
    for _router in (
        auth.router,
        tenants.router,
        catalog.router,
        signals.router,
        signals_member.router,
        signal_governance.router,
        verification.router,
        disclosure.router,
        connections.router,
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
    _app.include_router(api)

    @_app.get("/health")
    def health():
        return {"status": "ok"}

    @_app.exception_handler(Exception)
    async def _unhandled_exception(request: Request, exc: Exception):
        # 未捕获异常只回通用文案，堆栈写服务端日志，不向客户端泄露内部细节
        logger.exception("未捕获异常：%s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "服务器内部错误"},
            headers={
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "no-store",
            },
        )

    # 前端构建产物（frontend/dist）存在时由后端直接托管；开发时也可用 `npm run dev` 走代理。
    if (FRONTEND_DIST / "index.html").is_file():
        if (FRONTEND_DIST / "assets").is_dir():
            _app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

        _dist_root = FRONTEND_DIST.resolve()

        @_app.get("/{full_path:path}", include_in_schema=False)
        def spa_fallback(full_path: str):
            if full_path == "api" or full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not Found")
            if not docs_enabled:
                p = full_path.rstrip("/")
                if p in _DOC_PATHS or p.startswith("docs/"):
                    raise HTTPException(status_code=404, detail="Not Found")
            candidate = (_dist_root / full_path).resolve()
            if full_path and candidate.is_file() and _dist_root in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(_dist_root / "index.html")

    return _app


app = build_app()
