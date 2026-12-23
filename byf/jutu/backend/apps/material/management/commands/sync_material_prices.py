"""定时同步材料行情价。

用法：
    python manage.py sync_material_prices              # 按后台配置的 provider 执行
    python manage.py sync_material_prices --dry-run     # 试运行，不写库
    python manage.py sync_material_prices --provider excel   # 临时指定数据源

服务器 crontab 示例（每天 08:30）：
    30 8 * * 1-5 cd /opt/jutu/backend && .venv/bin/python manage.py sync_material_prices >> /var/log/jutu/sync.log 2>&1
"""
from django.core.management.base import BaseCommand

from apps.material.models import SyncProvider
from apps.material.sync import run_sync


class Command(BaseCommand):
    help = "按已配置的数据源同步材料行情价（manual 模式空跑，绝不外联）"

    def add_arguments(self, parser):
        parser.add_argument("--provider", choices=SyncProvider.values, default=None,
                            help="临时指定数据源，不传则用后台配置")
        parser.add_argument("--dry-run", action="store_true", help="试运行，不写库")

    def handle(self, *args, **options):
        log = run_sync(provider_key=options["provider"], triggered_by=None,
                       dry_run=options["dry_run"])
        self.stdout.write(f"[{log.status}] {log.provider}: {log.message}")
