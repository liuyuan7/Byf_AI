"""用户管理：列表、创建、编辑、停用、重置密码、Excel 批量导入。

三条规则（需求 V0.7 第 9 条 / V0.10）：
1. 手机号即账号，全库唯一；重复时明确告知是哪个号码；
2. Excel 导入遇重复行**跳过不入库，其余照常导入**，逐行返回失败原因；
3. 停用不删除：历史单据要能显示"当时是谁"。
"""
import io

from django.db import transaction
from django.utils import timezone
from openpyxl import Workbook, load_workbook
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import FormParser, MultiPartParser

from apps.core.exceptions import BizError, ok
from apps.core.models import Supplier, SysRole, SysUser, SysUserRole, UserStatus, UserType
from apps.core.permissions import require_perm
from apps.core.serializers import user_detail
from apps.core.services import audit, invalidate_perm_cache, paginate
from apps.core.views_auth import validate_password_strength

DEFAULT_PWD = "Jutu@1234"


def _clean_mobile(value) -> str:
    return str(value or "").strip().replace(" ", "")


def _resolve_roles(codes) -> list[SysRole]:
    if not codes:
        return []
    if isinstance(codes, str):
        codes = [c.strip() for c in codes.replace("，", ",").split(",") if c.strip()]
    roles = list(SysRole.objects.filter(code__in=codes, status="enabled"))
    missing = set(codes) - {r.code for r in roles}
    if missing:
        raise BizError(f"角色不存在：{', '.join(sorted(missing))}")
    return roles


def _set_roles(user: SysUser, roles: list[SysRole]):
    SysUserRole.objects.filter(user=user).delete()
    SysUserRole.objects.bulk_create([SysUserRole(user=user, role=r) for r in roles], ignore_conflicts=True)
    if not roles and user.status == UserStatus.ACTIVE:
        user.status = UserStatus.PENDING_ROLE
    elif roles and user.status == UserStatus.PENDING_ROLE:
        user.status = UserStatus.ACTIVE
    user.save(update_fields=["status"])
    invalidate_perm_cache([user.id])


@api_view(["GET"])
def user_list(request):
    require_perm(request.user, "admin:user:view")
    qs = SysUser.objects.filter(deleted_at__isnull=True).select_related("supplier").prefetch_related("user_roles")
    keyword = request.query_params.get("keyword", "").strip()
    if keyword:
        from django.db.models import Q

        qs = qs.filter(Q(mobile__icontains=keyword) | Q(name__icontains=keyword)
                       | Q(english_name__icontains=keyword))
    if status := request.query_params.get("status"):
        qs = qs.filter(status=status)
    if user_type := request.query_params.get("user_type"):
        qs = qs.filter(user_type=user_type)
    if role_code := request.query_params.get("role"):
        qs = qs.filter(user_roles__role__code=role_code)
    if supplier_id := request.query_params.get("supplier_id"):
        qs = qs.filter(supplier_id=supplier_id)
    qs = qs.distinct().order_by("-id")
    return ok(paginate(qs, request, user_detail))


@api_view(["POST"])
def user_create(request):
    require_perm(request.user, "admin:user:create")
    data = request.data
    mobile = _clean_mobile(data.get("mobile"))
    name = str(data.get("name", "")).strip()
    if not mobile or not name:
        raise BizError("手机号和姓名必填")
    if not (mobile.isdigit() and len(mobile) == 11):
        raise BizError(f"手机号格式不正确：{mobile}")
    if SysUser.objects.filter(mobile=mobile, deleted_at__isnull=True).exists():
        raise BizError(f"手机号 {mobile} 已存在，请勿重复创建")

    user_type = data.get("user_type", UserType.INTERNAL)
    supplier = None
    if user_type == UserType.SUPPLIER:
        supplier_id = data.get("supplier_id")
        supplier = Supplier.objects.filter(pk=supplier_id).first() if supplier_id else None
        if not supplier:
            raise BizError("供应商账号必须选择所属供应商企业")

    roles = _resolve_roles(data.get("role_codes"))
    password = str(data.get("password") or DEFAULT_PWD)
    validate_password_strength(password, mobile)

    with transaction.atomic():
        user = SysUser(
            mobile=mobile, name=name, english_name=str(data.get("english_name", "")).strip(),
            user_type=user_type, email=str(data.get("email", "")).strip(),
            supplier=supplier, status=UserStatus.ACTIVE if roles else UserStatus.PENDING_ROLE,
            must_change_pwd=True, remark=str(data.get("remark", "")).strip(),
        )
        user.set_password(password)
        user.save()
        _set_roles(user, roles)

    audit("user_create", module="admin", target_type="sys_user", target_id=user.id,
          detail={"mobile": mobile, "roles": [r.code for r in roles]})
    return ok({"id": user.id, "initial_password": password}, message="账号已创建")


@api_view(["GET", "PUT"])
def user_detail_view(request, pk: int):
    user = SysUser.objects.filter(pk=pk, deleted_at__isnull=True).first()
    if not user:
        raise BizError("用户不存在", code=404)
    if request.method == "GET":
        require_perm(request.user, "admin:user:view")
        return ok(user_detail(user))

    require_perm(request.user, "admin:user:edit")
    data = request.data
    if "name" in data:
        user.name = str(data["name"]).strip()
    if "english_name" in data:
        user.english_name = str(data["english_name"]).strip()
    if "email" in data:
        user.email = str(data["email"]).strip()
    if "remark" in data:
        user.remark = str(data["remark"]).strip()
    if "supplier_id" in data:
        user.supplier = Supplier.objects.filter(pk=data["supplier_id"]).first()
    if "mobile" in data and _clean_mobile(data["mobile"]) != user.mobile:
        raise BizError("手机号是登录账号，不支持直接修改；确需变更请新建账号后停用旧账号")
    user.save()

    if "role_codes" in data:
        roles = _resolve_roles(data["role_codes"])
        _set_roles(user, roles)
    audit("user_update", module="admin", target_type="sys_user", target_id=user.id,
          detail={"fields": list(data.keys())})
    return ok(user_detail(user), message="已保存")


@api_view(["POST"])
def user_status(request, pk: int):
    require_perm(request.user, "admin:user:edit")
    user = SysUser.objects.filter(pk=pk, deleted_at__isnull=True).first()
    if not user:
        raise BizError("用户不存在", code=404)
    target = str(request.data.get("status", "")).strip()
    if target not in (UserStatus.ACTIVE, UserStatus.FROZEN, UserStatus.DISABLED):
        raise BizError("状态值不合法")
    if target == UserStatus.ACTIVE and not user.roles.exists():
        raise BizError("该用户没有角色，请先分配角色再启用")
    user.status = target
    user.token_version += 1  # 立即踢下线
    user.save(update_fields=["status", "token_version"])
    audit("user_status", module="admin", target_type="sys_user", target_id=user.id,
          detail={"status": target})
    return ok(message="已更新")


@api_view(["POST"])
def user_reset_password(request, pk: int):
    require_perm(request.user, "admin:user:resetpwd")
    user = SysUser.objects.filter(pk=pk, deleted_at__isnull=True).first()
    if not user:
        raise BizError("用户不存在", code=404)
    new_pwd = str(request.data.get("new_password") or DEFAULT_PWD)
    validate_password_strength(new_pwd, user.mobile)
    user.set_password(new_pwd)
    user.must_change_pwd = True
    user.token_version += 1
    user.save(update_fields=["password", "must_change_pwd", "token_version"])
    audit("user_resetpwd", module="admin", target_type="sys_user", target_id=user.id)
    return ok({"initial_password": new_pwd}, message="密码已重置，请转告本人并提醒首次登录改密")


@api_view(["GET"])
def user_import_template(request):
    """下载导入模板。列名固定，自己排版的文件会被拒（避免解析歧义）。"""
    require_perm(request.user, "admin:user:import")
    wb = Workbook()
    ws = wb.active
    ws.title = "用户导入"
    headers = ["姓名", "手机号", "角色编码", "用户类型", "供应商编码", "英文名", "邮箱"]
    ws.append(headers)
    ws.append(["王芳", "13900000002", "inspector", "internal", "", "Wang Fang", ""])
    ws.append(["赵经理", "13900000001", "supplier", "supplier", "SUP-001", "Zhao", ""])
    for idx, width in enumerate([14, 16, 22, 12, 16, 16, 24], start=1):
        ws.column_dimensions[chr(64 + idx)].width = width

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    from django.http import HttpResponse

    resp = HttpResponse(
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    resp["Content-Disposition"] = 'attachment; filename="user_import_template.xlsx"'
    return resp


@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser])
def user_import(request):
    """批量导入：重复行跳过，其余照常导入，逐行返回结果。"""
    require_perm(request.user, "admin:user:import")
    file_obj = request.FILES.get("file")
    if not file_obj:
        raise BizError("请上传 Excel 文件")
    if not file_obj.name.lower().endswith((".xlsx", ".xlsm")):
        raise BizError("仅支持 .xlsx 格式，请使用平台模板")

    try:
        wb = load_workbook(file_obj, data_only=True)
    except Exception:  # noqa: BLE001
        raise BizError("文件无法解析，请确认使用的是平台模板")
    ws = wb.active
    rows = list(ws.iter_rows(min_row=1, values_only=True))
    if not rows:
        raise BizError("文件内容为空")

    header = [str(c or "").strip() for c in rows[0]]
    required_cols = ["姓名", "手机号", "角色编码"]
    missing = [c for c in required_cols if c not in header]
    if missing:
        raise BizError(f"模板列缺失：{'、'.join(missing)}，请下载最新模板")

    col = {name: header.index(name) for name in header if name}
    created, skipped, failed = 0, 0, []

    for idx, row in enumerate(rows[1:], start=2):
        def cell(key):
            i = col.get(key)
            return "" if i is None or i >= len(row) or row[i] is None else str(row[i]).strip()

        name, mobile = cell("姓名"), _clean_mobile(cell("手机号"))
        role_codes = [c for c in cell("角色编码").replace("，", ",").split(",") if c]
        if not name and not mobile:
            continue  # 空行
        if not name or not mobile:
            failed.append({"row": idx, "mobile": mobile, "reason": "姓名或手机号为空"})
            skipped += 1
            continue
        if not (mobile.isdigit() and len(mobile) == 11):
            failed.append({"row": idx, "mobile": mobile, "reason": "手机号格式不正确"})
            skipped += 1
            continue
        if SysUser.objects.filter(mobile=mobile, deleted_at__isnull=True).exists():
            failed.append({"row": idx, "mobile": mobile, "reason": f"手机号 {mobile} 已存在，已跳过"})
            skipped += 1
            continue

        user_type = cell("用户类型") or "internal"
        if user_type not in (UserType.INTERNAL, UserType.SUPPLIER):
            failed.append({"row": idx, "mobile": mobile, "reason": f"用户类型不合法：{user_type}"})
            skipped += 1
            continue
        supplier = None
        if user_type == UserType.SUPPLIER:
            supplier = Supplier.objects.filter(code=cell("供应商编码")).first()
            if not supplier:
                failed.append({"row": idx, "mobile": mobile,
                               "reason": f"供应商编码不存在：{cell('供应商编码')}"})
                skipped += 1
                continue
        try:
            roles = _resolve_roles(role_codes)
        except BizError as exc:
            failed.append({"row": idx, "mobile": mobile, "reason": exc.message})
            skipped += 1
            continue

        with transaction.atomic():
            user = SysUser(mobile=mobile, name=name, english_name=cell("英文名"),
                           email=cell("邮箱"), user_type=user_type, supplier=supplier,
                           status=UserStatus.ACTIVE if roles else UserStatus.PENDING_ROLE,
                           must_change_pwd=True)
            user.set_password(DEFAULT_PWD)
            user.save()
            _set_roles(user, roles)
        created += 1

    audit("user_import", module="admin",
          detail={"created": created, "skipped": skipped, "failed_rows": len(failed)})
    return ok({
        "created": created,
        "skipped": skipped,
        "failed": failed,
        "initial_password": DEFAULT_PWD,
    }, message=f"导入完成：成功 {created} 条，跳过 {skipped} 条")
