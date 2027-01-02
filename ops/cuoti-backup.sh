#!/bin/bash
# 每日在线热备份：数据库必做；带 --media 时额外打包上传的图片（建议每周一次）。
# 用法：cuoti-backup.sh [--media]
set -euo pipefail
APP_DIR="${APP_DIR:-/opt/cuoti}"
BACKUP_DIR="${BACKUP_DIR:-/opt/cuoti-backups}"
PY="${PYTHON:-$APP_DIR/.venv/bin/python}"
STATUS_FILE="${BACKUP_STATUS_FILE:-$APP_DIR/.backup_status.json}"
cd "$APP_DIR"
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR" || true
DB_FILE="$("$PY" main.py --backup "$BACKUP_DIR" | tail -1)"
find "$BACKUP_DIR" -maxdepth 1 -name 'mistakes_*.db' -type f -mtime +14 -delete
MEDIA_FILE=""
if [ "${1:-}" = "--media" ]; then
  STAMP=$(date +%Y%m%d)
  MEDIA_FILE="$BACKUP_DIR/media_${STAMP}.tar.gz"
  tar -czf "$MEDIA_FILE" -C "$APP_DIR/static" origin clean thumb figure anim 2>/dev/null || true
  chmod 600 "$MEDIA_FILE" || true
  find "$BACKUP_DIR" -maxdepth 1 -name 'media_*.tar.gz' -type f -mtime +28 -delete
fi
# 写入应用用户可读的备份状态（不含凭据/用户数据），供管理端只读指标接口展示。
"$PY" - "$STATUS_FILE" "$DB_FILE" "$MEDIA_FILE" <<'PY'
import datetime, json, os, sys
status_path, db_file, media_file = sys.argv[1:4]
try:
    with open(status_path, encoding="utf-8") as f:
        d = json.load(f)
    if not isinstance(d, dict):
        d = {}
except Exception:
    d = {}
now = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
if db_file and os.path.exists(db_file):
    d.update(last_db_at=now, last_db_file=os.path.basename(db_file),
             last_db_size=os.path.getsize(db_file))
if media_file and os.path.exists(media_file):
    d.update(last_media_at=now, last_media_file=os.path.basename(media_file),
             last_media_size=os.path.getsize(media_file))
d["updated_at"] = now
tmp = status_path + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    json.dump(d, f, ensure_ascii=False)
os.replace(tmp, status_path)
try:
    os.chmod(status_path, 0o644)
except OSError:
    pass
PY
chown cuoti:cuoti "$STATUS_FILE" 2>/dev/null || true
