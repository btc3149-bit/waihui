# 生产镜像：多阶段构建（前端 dist + 后端 app）。
# 构建上下文是仓库根目录（见 docker-compose.yml: context: . / dockerfile: backend/Dockerfile）
# 为什么 context 是根目录：Dockerfile 需要同时拿到 frontend/ 与 backend/。

# ---- 阶段 1：构建前端 ----
FROM node:22-alpine AS web
WORKDIR /web
# package*.json：有 package-lock.json（已提交时）就用 npm ci 锁版本，没有就退回 npm install
COPY frontend/package*.json ./
RUN if [ -f package-lock.json ]; then npm ci --no-audit --no-fund; else npm install --no-audit --no-fund; fi
COPY frontend/ ./
RUN npm run build

# ---- 阶段 2：后端运行时 ----
FROM python:3.12-slim
WORKDIR /app

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY backend/migrations ./migrations
# app/main.py 的 FRONTEND_DIST = 仓库根 / frontend / dist；容器里对应 /frontend/dist
COPY --from=web /web/dist /frontend/dist

COPY backend/docker-entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

EXPOSE 8000
ENTRYPOINT ["/entrypoint.sh"]
