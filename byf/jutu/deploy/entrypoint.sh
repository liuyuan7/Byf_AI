#!/bin/sh
# BYF·聚途平台 后端容器启动脚本：等库就绪 → 迁移 → 收静态 → 初始化（可选）→ gunicorn
set -e

echo "[entrypoint] waiting for postgres..."
python - <<'PYEOF'
import os, sys, time
import psycopg

for i in range(60):
    try:
        psycopg.connect(
            host=os.getenv("DB_HOST", "db"),
            port=os.getenv("DB_PORT", "5432"),
            user=os.getenv("DB_USER", "jutu"),
            password=os.getenv("DB_PASSWORD", "jutu"),
            dbname=os.getenv("DB_NAME", "jutu"),
            connect_timeout=3,
        ).close()
        print("[entrypoint] db is ready")
        sys.exit(0)
    except Exception as e:
        print(f"  attempt {i+1}/60: {type(e).__name__}")
        time.sleep(1)
print("[entrypoint] FATAL: db not reachable after 60s")
sys.exit(1)
PYEOF

echo "[entrypoint] applying migrations..."
python manage.py migrate --noinput

echo "[entrypoint] collecting static files..."
python manage.py collectstatic --noinput

# 首次部署设 SEED_ON_START=1，会幂等初始化：权限树/7内置角色/管理员与演示账号/演示产品与字段模板
# 重复执行不会覆盖你改过的密码和模板；初始化完成后建议改回 0
if [ "${SEED_ON_START:-0}" = "1" ]; then
    echo "[entrypoint] running seed_init..."
    python manage.py seed_init || echo "[entrypoint] seed_init failed (non-fatal)"
fi

echo "[entrypoint] starting gunicorn on 0.0.0.0:8000"
exec gunicorn config.wsgi:bind 0.0.0.0:8000 \
    --workers "${GUNICORN_WORKERS:-3}" \
    --threads 2 \
    --timeout 60 \
    --access-logfile - \
    --error-logfile -
