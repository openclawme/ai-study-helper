#!/bin/bash
# 每日在线热备份：数据库必做；带 --media 时额外打包上传的图片（建议每周一次）。
# 用法：cuoti-backup.sh [--media]
set -euo pipefail
APP_DIR="${APP_DIR:-/opt/cuoti}"
BACKUP_DIR="${BACKUP_DIR:-/opt/cuoti-backups}"
PY="${PYTHON:-$APP_DIR/.venv/bin/python}"
cd "$APP_DIR"
mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR" || true
"$PY" main.py --backup "$BACKUP_DIR" >/dev/null
find "$BACKUP_DIR" -maxdepth 1 -name 'mistakes_*.db' -type f -mtime +14 -delete
if [ "${1:-}" = "--media" ]; then
  STAMP=$(date +%Y%m%d)
  TAR="$BACKUP_DIR/media_${STAMP}.tar.gz"
  tar -czf "$TAR" -C "$APP_DIR/static" origin clean thumb figure anim 2>/dev/null || true
  chmod 600 "$TAR" || true
  find "$BACKUP_DIR" -maxdepth 1 -name 'media_*.tar.gz' -type f -mtime +28 -delete
fi
