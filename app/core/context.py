"""请求上下文管理

提供线程安全的请求上下文存储，用于在请求处理过程中传递信息。
"""

from contextvars import ContextVar
from typing import Optional
from dataclasses import dataclass


@dataclass
class RequestContext:
    """请求上下文信息"""
    api_key_name: Optional[str] = None
    request_id: Optional[str] = None
    cache_enabled: bool = True


# 使用 ContextVar 实现线程安全的请求上下文
_request_context: ContextVar[Optional[RequestContext]] = ContextVar("request_context", default=None)


def set_request_context(api_key_name: Optional[str] = None, request_id: Optional[str] = None, cache_enabled: bool = True) -> None:
    """设置当前请求的上下文信息"""
    _request_context.set(RequestContext(api_key_name=api_key_name, request_id=request_id, cache_enabled=cache_enabled))


def get_request_context() -> Optional[RequestContext]:
    """获取当前请求的上下文信息"""
    return _request_context.get()


def get_current_api_key_name() -> Optional[str]:
    """获取当前请求使用的 API Key 名称"""
    ctx = _request_context.get()
    return ctx.api_key_name if ctx else None


def clear_request_context() -> None:
    """清除请求上下文"""
    _request_context.set(None)
