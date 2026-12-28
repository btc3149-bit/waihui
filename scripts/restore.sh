#!/usr/bin/env bash
# 数据库恢复：解密备份 → pg_restore 到容器里的库。
#
# 用法：
#   BACKUP_PASSPHRASE='<备份口令>' scripts/restore.sh backups/forex-20261228-120000.dump.enc
# 可选环境变量：PG_CONTAINER（默认 forex-db；本机开发库 forex-pg）、PG_USER/PG_DB。
#
# 注意：pg_restore --clean --if-exists 会先删再建被备份里的表/策略，恢复前请确认目标库正确。
# 恢复完成后建议重启 api 容器（连接池旧连接与新数据无关，但更干净）：docker compose restart api
set -euo pipefail

FILE="${1:?用法: scripts/restore.sh <备份文件.dump.enc>}"
PG_CONTAINER="${PG_CONTAINER:-forex-db}"
PG_USER="${PG_USER:-forex}"
PG_DB="${PG_DB:-forex}"
: "${BACKUP_PASSPHRASE:?请设置 BACKUP_PASSPHRASE（备份加密口令）}"

if [ ! -f "$FILE" ]; then
  echo "[restore] 找不到备份文件：$FILE" >&2
  exit 1
fi

echo "[restore] 解密并恢复到 $PG_CONTAINER/$PG_DB ..."
openssl enc -d -aes-256-cbc -pbkdf2 -pass env:BACKUP_PASSPHRASE -in "$FILE" \
  | docker exec -i "$PG_CONTAINER" pg_restore -U "$PG_USER" -d "$PG_DB" --clean --if-exists --no-owner
echo "[restore] 完成。建议：docker compose restart api；并用 /health 与登录确认。"
