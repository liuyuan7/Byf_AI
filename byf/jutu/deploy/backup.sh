#!/bin/bash
# BYF·聚途平台 每日备份脚本（数据库 + 上传附件）
# 建议 crontab: 10 2 * * * /opt/jutu/deploy/backup.sh
set -e
cd "$(dirname "$0")"

BACKUP_DIR=${BACKUP_DIR:-/opt/jutu/backups}
KEEP_DAYS=${KEEP_DAYS:-14}
TODAY=$(date +%F)
DEST="$BACKUP_DIR/$TODAY"
mkdir -p "$DEST"

# 1. 数据库（经 docker 容器导出）
docker compose exec -T db pg_dump -U jutu jutu | gzip > "$DEST/db-jutu.sql.gz"

# 2. 上传附件（media 卷在 backend 容器 /app/media）
docker compose exec -T backend tar czf - /app/media > "$DEST/media.tar.gz"

# 3. 清理过期备份
find "$BACKUP_DIR" -maxdepth 1 -type d -mtime +"$KEEP_DAYS" -exec rm -rf {} \;

echo "[backup] done: $DEST ($(du -sh "$DEST" | cut -f1))"
