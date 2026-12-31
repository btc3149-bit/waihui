#!/bin/sh
# API 容器启动脚本：建表/超管（首次）→ RLS 迁移（幂等）→ 启动 uvicorn
set -e

echo "[entrypoint] seed（首次创建超管；已存在则不动密码）"
python -m app.seed

echo "[entrypoint] 接入目录种子（券商 / 交易所，幂等）"
python -m app.seed_catalog

echo "[entrypoint] RLS 迁移（创建 forex_app 角色 + 策略，幂等）"
python -m app.migrate_rls

echo "[entrypoint] 启动 API"
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
