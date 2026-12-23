"""统一异常与响应格式。前端只认 {code, message, data} 这一种结构。"""
import logging

from rest_framework import status
from rest_framework.response import Response

# 注意：不要在这里 import rest_framework.views。
# DRF 初始化 default_permission_classes 时会导入 views，views 又加载本模块的
# exception handler，模块级导入会形成循环。改成函数内延迟导入。

logger = logging.getLogger("jutu")


class BizError(Exception):
    """业务异常。code 表达业务语义，http_status 取真实状态码，二者保持一致。

    为什么不能一律回 200：前端拦截器靠 HTTP 401 判断"跳登录页"，
    靠 403 判断"提示没权限"。全包成 200 会导致登录失效却停在原地。
    参数校验类错误（code=400）仍回 200，避免浏览器控制台一片红。
    """

    _HTTP_MAP = {401: 401, 403: 403, 404: 404, 405: 405, 429: 429}

    def __init__(self, message: str, code: int = 400, http_status: int | None = None, data=None):
        self.message = message
        self.code = code
        self.http_status = http_status if http_status is not None else self._HTTP_MAP.get(code, 200)
        self.data = data
        super().__init__(message)


def ok(data=None, message: str = "ok"):
    return Response({"code": 0, "message": message, "data": data}, status=status.HTTP_200_OK)


def fail(message: str, code: int = 400, http_status: int = 200, data=None):
    return Response({"code": code, "message": message, "data": data}, status=http_status)


def api_exception_handler(exc, context):
    """把 DRF 的异常也包装成统一结构，前端不用写两套判断。"""
    from rest_framework.views import exception_handler as drf_exception_handler

    if isinstance(exc, BizError):
        return Response(
            {"code": exc.code, "message": exc.message, "data": exc.data},
            status=exc.http_status,
        )

    response = drf_exception_handler(exc, context)
    if response is None:
        logger.exception("未捕获异常: %s", exc)
        return Response(
            {"code": 500, "message": "服务器内部错误，请联系管理员", "data": None},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    detail = response.data
    if isinstance(detail, dict):
        # 取第一个字段错误，前端只展示一句人话
        first_key = next(iter(detail), None)
        first_val = detail.get(first_key)
        if isinstance(first_val, (list, tuple)) and first_val:
            message = str(first_val[0])
        else:
            message = str(first_val) if first_val else "请求参数有误"
        if first_key and first_key != "detail":
            message = f"{first_key}: {message}"
    elif isinstance(detail, (list, tuple)) and detail:
        message = str(detail[0])
    else:
        message = str(detail)

    if response.status_code == 401:
        message = "登录已失效，请重新登录"
    elif response.status_code == 403:
        message = "没有该操作权限"
    elif response.status_code == 404:
        message = "请求的资源不存在"

    # HTTP 层保留真实状态码：401/403/429 必须让前端拦截器能识别，
    # 一律包成 200 会导致"登录失效却跳不到登录页"。参数校验错误仍回 200。
    http_status = response.status_code
    if http_status == 400:
        http_status = 200

    return Response(
        {"code": response.status_code, "message": message, "data": None},
        status=http_status,
    )
