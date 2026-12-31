#!/usr/bin/env bash
# 数据库备份：docker 容器里 pg_dump -Fc → openssl AES-256-CBC 加密 → 备份目录 → 按保留策略清理
#
# 用法（建议放 cron）：
#   BACKUP_PASSPHRASE='<备份口令>' BACKUP_DIR=/var/backups/forex scripts/backup.sh
# 可选环境变量：
#   PG_CONTAINER  postgres 容器名（compose 默认 forex-db；本机开发库是 forex-pg）
#   PG_USER/PG_DB 默认 forex / forex
#   R2_REMOTE    （可选）rclone 目标，如 r2:updusk-backups/forex；设了且装了 rclone 会在自检通过后上传到 Cloudflare R2
#
# 保留策略：日备保留最近 7 份；每周一 1 份保留 4 份（约 1 个月）；每月 1 号 1 份保留 6 份。
# 备份口令（BACKUP_PASSPHRASE）丢失则备份无法解密——请单独保存在密码管理器，不要和备份放一起。
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-./backups}"
PG_CONTAINER="${PG_CONTAINER:-forex-db}"
PG_USER="${PG_USER:-forex}"
PG_DB="${PG_DB:-forex}"
: "${BACKUP_PASSPHRASE:?请设置 BACKUP_PASSPHRASE（备份加密口令，丢失无法恢复）}"

mkdir -p "$BACKUP_DIR"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="$BACKUP_DIR/forex-$STAMP.dump.enc"
TMP="$OUT.part"
# 中途失败（pg_dump 报错 / 口令不对 / 磁盘满）时不留半截文件：先写 .part，自检通过再改名为正式文件名
trap 'rm -f "$TMP"' EXIT

docker exec "$PG_CONTAINER" pg_dump -U "$PG_USER" -d "$PG_DB" -Fc \
  | openssl enc -aes-256-cbc -pbkdf2 -salt -pass env:BACKUP_PASSPHRASE -out "$TMP"

# 自检：能解密出 pg_dump 魔数（PGDMP）才算成功
if [ "$(openssl enc -d -aes-256-cbc -pbkdf2 -pass env:BACKUP_PASSPHRASE -in "$TMP" 2>/dev/null | head -c 5)" != "PGDMP" ]; then
  echo "[backup] 自检失败：解密结果不是 pg_dump 格式，删除临时文件 $TMP" >&2
  exit 1
fi
mv "$TMP" "$OUT"
trap - EXIT
echo "[backup] 完成：${OUT}（$(du -h "${OUT}" | cut -f1)）"

# 可选：上传到 Cloudflare R2（rclone）。R2_REMOTE 形如 r2:updusk-backups/forex；未设置或没装 rclone 则跳过。
if [ -n "${R2_REMOTE:-}" ]; then
  if command -v rclone >/dev/null 2>&1; then
    rclone copy "$OUT" "$R2_REMOTE"
    echo "[backup] 已上传 R2：$R2_REMOTE/$(basename "$OUT")"
  else
    echo "[backup] R2_REMOTE 已设置但未找到 rclone，跳过 R2 上传（仅本地备份）" >&2
  fi
fi

# 保留策略（按文件名里的日期排序）；Windows Git Bash 下 python3 可能是应用商店占位符，自动回退到 python
PY_BIN=""
for cand in python3 python; do
  if command -v "$cand" >/dev/null 2>&1 && "$cand" -c 'import sys' >/dev/null 2>&1; then
    PY_BIN="$cand"
    break
  fi
done
if [ -z "$PY_BIN" ]; then
  echo "[backup] 未找到可用的 python，跳过保留策略清理（备份已生成，请手动清理旧备份）" >&2
  exit 0
fi
"$PY_BIN" - "$BACKUP_DIR" <<'PY'
import os, sys
from datetime import datetime

d = sys.argv[1]
files = sorted(f for f in os.listdir(d) if f.startswith("forex-") and f.endswith(".dump.enc"))
if not files:
    sys.exit(0)

def dt(name):
    try:
        return datetime.strptime(name[6:21], "%Y%m%d-%H%M%S")
    except ValueError:
        return None

parsed = [(f, dt(f)) for f in files]
parsed = [(f, t) for f, t in parsed if t]
keep = set()
# 日备 7
keep |= {f for f, _ in parsed[-7:]}
# 周备 4（周一）
weekly = [f for f, t in parsed if t.weekday() == 0]
keep |= set(weekly[-4:])
# 月备 6（每月 1 号）
monthly = [f for f, t in parsed if t.day == 1]
keep |= set(monthly[-6:])
removed = 0
for f, _ in parsed:
    if f not in keep:
        os.remove(os.path.join(d, f))
        removed += 1
print(f"[backup] 保留 {len(keep)} 份，清理 {removed} 份旧备份")
PY
