"""请求上下文：把 request 放进 contextvar，服务层写审计日志时取 IP / UA 不用层层传参。"""
import uuid
from contextvars import ContextVar

_current_request = ContextVar("current_request", default=None)


def get_current_request():
    return _current_request.get()


def current_ip() -> str:
    req = _current_request.get()
    if not req:
        return ""
    xff = req.META.get("HTTP_X_FORWARDED_FOR", "")
    if xff:
        return xff.split(",")[0].strip()
    return req.META.get("REMOTE_ADDR", "") or ""


def current_ua() -> str:
    req = _current_request.get()
    if not req:
        return ""
    return (req.META.get("HTTP_USER_AGENT", "") or "")[:255]


class RequestContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.request_id = request.META.get("HTTP_X_REQUEST_ID") or uuid.uuid4().hex[:16]
        token = _current_request.set(request)
        try:
            response = self.get_response(request)
        finally:
            _current_request.reset(token)
        response["X-Request-Id"] = request.request_id
        return response
