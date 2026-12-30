// Cloudflare Worker：静态资源（Vue SPA）+ API 反代到隧道入口 api.updusk.com。
// /api/*、/health、/docs、/openapi.json 走 fetch 原样透传；其余交给 ASSETS（SPA fallback）。

const API_PATHS = ["/health", "/docs", "/openapi.json"];

function isApiPath(pathname) {
  return pathname.startsWith("/api/") || API_PATHS.includes(pathname);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (isApiPath(url.pathname)) {
      const upstream = new URL(request.url);
      upstream.hostname = (env.API_HOST || "api.updusk.com");
      return fetch(new Request(upstream.toString(), request));
    }
    return env.ASSETS.fetch(request);
  },
};
