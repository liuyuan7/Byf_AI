"""增量授权：新增「材料价格」权限，授予除销售、供应商外的内部角色。

现有库在 bootstrap 时不会重跑 seed_init（空库才跑），所以新权限必须通过
数据迁移补齐，否则老库里非销售角色看不到菜单。
"""
from django.db import migrations


def add_material_price_perm(apps, schema_editor):
    SysPermission = apps.get_model("core", "SysPermission")
    SysRole = apps.get_model("core", "SysRole")
    SysRolePermission = apps.get_model("core", "SysRolePermission")

    mod, _ = SysPermission.objects.update_or_create(
        code="material",
        defaults={"name": "材料价格", "ptype": "module", "parent": None, "sort": 50},
    )
    page, _ = SysPermission.objects.update_or_create(
        code="material:price",
        defaults={"name": "原材料价格", "ptype": "page", "parent": mod, "sort": 0},
    )
    view, _ = SysPermission.objects.update_or_create(
        code="material:price:view",
        defaults={"name": "查看", "ptype": "button", "parent": page, "sort": 0},
    )

    # 非销售的内部角色可见；sales 和 supplier 不授予
    for code in ("inspector", "purchaser", "quoter", "boss", "admin"):
        role = SysRole.objects.filter(code=code).first()
        if role:
            SysRolePermission.objects.get_or_create(role=role, permission=view)


def remove_material_price_perm(apps, schema_editor):
    SysPermission = apps.get_model("core", "SysPermission")
    SysPermission.objects.filter(code__in=["material:price:view", "material:price", "material"]).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(add_material_price_perm, remove_material_price_perm),
    ]
