"""导入独立验证版的 50 个牌号与 56 条真实行情价等初始数据（幂等，仅空表时写入）。"""
import json
from pathlib import Path

from django.db import migrations


def seed(apps, schema_editor):
    seed_file = Path(__file__).resolve().parent / "material_seed.json"
    with seed_file.open("r", encoding="utf-8") as f:
        data = json.load(f)

    Grade = apps.get_model("material", "MaterialGrade")
    Price = apps.get_model("material", "MarketPrice")
    Quote = apps.get_model("material", "QuoteMaterialPrice")
    Deal = apps.get_model("material", "ActualDeal")
    Route = apps.get_model("material", "FreightRoute")

    if Grade.objects.exists():
        return

    grade_map = {}
    for idx, g in enumerate(data["grades"]):
        row, _ = Grade.objects.get_or_create(
            name=g["name"],
            defaults={
                "category": g["category"], "standard": g["standard"],
                "common_spec": g["common_spec"], "is_common": bool(g["is_common"]),
                "status": "enabled", "sort": idx,
            },
        )
        grade_map[g["id"]] = row.id

    for p in data["prices"]:
        Price.objects.create(
            grade_id=grade_map[p["grade_id"]], region=p["region"], market="",
            mill=p.get("mill", ""), spec=p.get("spec", ""), process="", basis="仓库自提",
            price=p["price"], data_kind=p.get("kind", "实价"),
            source_note=p.get("src", ""), quote_date=p["quote_date"],
        )
    for q in data["quotes"]:
        Quote.objects.create(
            grade_id=grade_map[q["grade_id"]], quote_no=q["quote_no"],
            region=q.get("region", ""), spec=q.get("spec", ""), price=q["price"],
            quote_date=q["quote_date"], note=q.get("note", ""), status=q.get("status", "pending"),
        )
    for d in data["deals"]:
        Deal.objects.create(
            grade_id=grade_map[d["grade_id"]], region=d.get("region", ""),
            spec=d.get("spec", ""), deal_price=d["price"],
            deal_date=d["quote_date"], note=d.get("note", ""),
        )
    for r in data["routes"]:
        Route.objects.create(
            origin=r["origin"], destination=r["destination"],
            distance_km=r.get("km"), estimated_price=r["price"],
        )


def unseed(apps, schema_editor):
    for name in ("MarketPrice", "QuoteMaterialPrice", "ActualDeal", "FreightRoute", "MaterialGrade"):
        apps.get_model("material", name).objects.all().delete()


class Migration(migrations.Migration):
    dependencies = [
        ("material", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed, unseed),
    ]
