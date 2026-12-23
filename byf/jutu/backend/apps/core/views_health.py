from django.db import connection
from django.http import JsonResponse
from django.utils import timezone


def health(request):
    """健康检查：给负载均衡/容器探活用，不涉及鉴权。"""
    db_ok = True
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
    except Exception:  # noqa: BLE001
        db_ok = False
    return JsonResponse({
        "code": 0 if db_ok else 500,
        "message": "ok" if db_ok else "database unavailable",
        "data": {"db": db_ok, "time": timezone.localtime().isoformat()},
    })
