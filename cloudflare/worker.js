// Cloudflare Worker：静态资源（Vue SPA）+ API 反代到隧道入口 api.updusk.com。
// /api/*、/health、/docs、/openapi.json 走 fetch 原样透传；其余交给 ASSETS（SPA fallback）。
// 统一在 Worker 层追加安全响应头（静态资源与 API 都生效；frontend/public/_headers 在 Workers Static Assets 下实测未生效，以本文件为准）。

const API_PATHS = ["/health", "/docs", "/openapi.json"];

// 安全响应头：只补安全项，不动上游的 Content-Type / Cache-Control / Content-Length 等业务头
const SECURITY_HEADERS = {
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "strict-origin-when-cross-origin",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
  "Cross-Origin-Opener-Policy": "same-origin",
};

// 前端 SPA 的内容安全策略（资源全部同源；Vue/Element Plus 运行时需要内联 style，故 style-src 放 'unsafe-inline'）
const HTML_CSP =
  "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; " +
  "img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; " +
  "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'";

function isApiPath(pathname) {
  return pathname.startsWith("/api/") || API_PATHS.includes(pathname);
}

function harden(response) {
  const headers = new Headers(response.headers);
  for (const key of Object.keys(SECURITY_HEADERS)) headers.set(key, SECURITY_HEADERS[key]);
  const ct = (headers.get("Content-Type") || "").toLowerCase();
  if (ct.includes("text/html")) headers.set("Content-Security-Policy", HTML_CSP);
  // 204/304/HEAD 等没有响应体：原样透传状态码与头，避免 Response 构造报错
  if (response.body === null) {
    return new Response(null, { status: response.status, statusText: response.statusText, headers });
  }
  return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (isApiPath(url.pathname)) {
      const upstream = new URL(request.url);
      upstream.hostname = env.API_HOST || "api.updusk.com";
      const resp = await fetch(new Request(upstream.toString(), request));
      return harden(resp);
    }
    const resp = await env.ASSETS.fetch(request);
    return harden(resp);
  },
};
