"""异常处理器 - OpenAI兼容的错误响应"""

from fastapi import Request, status
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from enum import Enum
from typing import Dict, Any, Optional


class ProviderErrorCode(Enum):
    """
    Provider 标准错误码枚举
    
    Requirements: 1.5, 11.1
    """
    # Provider 相关错误
    PROVIDER_NOT_FOUND = "PROVIDER_NOT_FOUND"       # Provider 不存在
    PROVIDER_DISABLED = "PROVIDER_DISABLED"         # Provider 已禁用
    PROVIDER_ERROR = "PROVIDER_ERROR"               # Provider 内部错误
    
    # 模型相关错误
    MODEL_NOT_FOUND = "MODEL_NOT_FOUND"             # 模型不存在
    MODEL_NOT_SUPPORTED = "MODEL_NOT_SUPPORTED"     # 模型不支持该操作
    
    # 配置相关错误
    INVALID_CONFIG = "INVALID_CONFIG"               # 配置无效
    CONFIG_MISSING = "CONFIG_MISSING"               # 配置缺失
    
    # 认证相关错误
    AUTH_FAILED = "AUTH_FAILED"                     # 认证失败
    TOKEN_INVALID = "TOKEN_INVALID"                 # Token 无效
    TOKEN_EXPIRED = "TOKEN_EXPIRED"                 # Token 过期
    
    # 限流相关错误
    RATE_LIMITED = "RATE_LIMITED"                   # 请求频率超限
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"               # 配额超限
    NO_AVAILABLE_TOKEN = "NO_AVAILABLE_TOKEN"       # 无可用 Token
    
    # 网络相关错误
    NETWORK_ERROR = "NETWORK_ERROR"                 # 网络错误
    TIMEOUT_ERROR = "TIMEOUT_ERROR"                 # 请求超时
    
    # 请求相关错误
    INVALID_REQUEST = "INVALID_REQUEST"             # 请求无效
    STREAM_ERROR = "STREAM_ERROR"                   # 流式响应错误


# Provider 错误码到 HTTP 状态码的映射
PROVIDER_ERROR_STATUS_MAP: Dict[str, int] = {
    ProviderErrorCode.PROVIDER_NOT_FOUND.value: status.HTTP_404_NOT_FOUND,
    ProviderErrorCode.PROVIDER_DISABLED.value: status.HTTP_503_SERVICE_UNAVAILABLE,
    ProviderErrorCode.PROVIDER_ERROR.value: status.HTTP_502_BAD_GATEWAY,
    ProviderErrorCode.MODEL_NOT_FOUND.value: status.HTTP_404_NOT_FOUND,
    ProviderErrorCode.MODEL_NOT_SUPPORTED.value: status.HTTP_400_BAD_REQUEST,
    ProviderErrorCode.INVALID_CONFIG.value: status.HTTP_400_BAD_REQUEST,
    ProviderErrorCode.CONFIG_MISSING.value: status.HTTP_400_BAD_REQUEST,
    ProviderErrorCode.AUTH_FAILED.value: status.HTTP_401_UNAUTHORIZED,
    ProviderErrorCode.TOKEN_INVALID.value: status.HTTP_401_UNAUTHORIZED,
    ProviderErrorCode.TOKEN_EXPIRED.value: status.HTTP_401_UNAUTHORIZED,
    ProviderErrorCode.RATE_LIMITED.value: status.HTTP_429_TOO_MANY_REQUESTS,
    ProviderErrorCode.QUOTA_EXCEEDED.value: status.HTTP_429_TOO_MANY_REQUESTS,
    ProviderErrorCode.NO_AVAILABLE_TOKEN.value: status.HTTP_503_SERVICE_UNAVAILABLE,
    ProviderErrorCode.NETWORK_ERROR.value: status.HTTP_503_SERVICE_UNAVAILABLE,
    ProviderErrorCode.TIMEOUT_ERROR.value: status.HTTP_504_GATEWAY_TIMEOUT,
    ProviderErrorCode.INVALID_REQUEST.value: status.HTTP_400_BAD_REQUEST,
    ProviderErrorCode.STREAM_ERROR.value: status.HTTP_502_BAD_GATEWAY,
}

# Provider 错误码到错误类型的映射
PROVIDER_ERROR_TYPE_MAP: Dict[str, str] = {
    ProviderErrorCode.PROVIDER_NOT_FOUND.value: "invalid_request_error",
    ProviderErrorCode.PROVIDER_DISABLED.value: "api_error",
    ProviderErrorCode.PROVIDER_ERROR.value: "api_error",
    ProviderErrorCode.MODEL_NOT_FOUND.value: "invalid_request_error",
    ProviderErrorCode.MODEL_NOT_SUPPORTED.value: "invalid_request_error",
    ProviderErrorCode.INVALID_CONFIG.value: "invalid_request_error",
    ProviderErrorCode.CONFIG_MISSING.value: "invalid_request_error",
    ProviderErrorCode.AUTH_FAILED.value: "authentication_error",
    ProviderErrorCode.TOKEN_INVALID.value: "authentication_error",
    ProviderErrorCode.TOKEN_EXPIRED.value: "authentication_error",
    ProviderErrorCode.RATE_LIMITED.value: "rate_limit_error",
    ProviderErrorCode.QUOTA_EXCEEDED.value: "rate_limit_error",
    ProviderErrorCode.NO_AVAILABLE_TOKEN.value: "api_error",
    ProviderErrorCode.NETWORK_ERROR.value: "api_error",
    ProviderErrorCode.TIMEOUT_ERROR.value: "api_error",
    ProviderErrorCode.INVALID_REQUEST.value: "invalid_request_error",
    ProviderErrorCode.STREAM_ERROR.value: "api_error",
}


class ProviderException(Exception):
    """
    Provider 统一异常类
    
    用于封装所有 Provider 相关的错误，提供标准化的错误响应格式。
    
    Requirements:
    - 1.5: Provider 遇到错误时抛出标准化的 ProviderException
    - 11.1: 返回标准化错误响应，包含 provider name 和 error details
    
    Attributes:
        message: 错误消息
        error_code: 错误码 (ProviderErrorCode 枚举值或字符串)
        provider: Provider 名称
        details: 额外的错误详情
        context: 错误上下文信息
    """
    
    def __init__(
        self,
        message: str,
        error_code: str | ProviderErrorCode = ProviderErrorCode.PROVIDER_ERROR,
        provider: str = None,
        details: Dict[str, Any] = None,
        context: Dict[str, Any] = None,
    ):
        """
        初始化 ProviderException
        
        Args:
            message: 错误消息
            error_code: 错误码
            provider: Provider 名称
            details: 额外的错误详情 (如 retry_after, status 等)
            context: 错误上下文信息 (如 request_id, model 等)
        """
        self.message = message
        self.error_code = error_code.value if isinstance(error_code, ProviderErrorCode) else error_code
        self.provider = provider
        self.details = details or {}
        self.context = context or {}
        super().__init__(self.message)
    
    @property
    def http_status(self) -> int:
        """获取对应的 HTTP 状态码"""
        return PROVIDER_ERROR_STATUS_MAP.get(
            self.error_code, 
            status.HTTP_500_INTERNAL_SERVER_ERROR
        )
    
    @property
    def error_type(self) -> str:
        """获取 OpenAI 兼容的错误类型"""
        return PROVIDER_ERROR_TYPE_MAP.get(self.error_code, "api_error")
    
    def to_dict(self) -> Dict[str, Any]:
        """
        转换为标准化的错误响应字典
        
        Returns:
            符合 OpenAI 错误响应格式的字典
        """
        error = {
            "code": self.error_code,
            "message": self.message,
            "type": self.error_type,
        }
        
        if self.provider:
            error["provider"] = self.provider
        
        if self.details:
            error["details"] = self.details
        
        return {"error": error}
    
    def __str__(self) -> str:
        parts = [f"[{self.error_code}]"]
        if self.provider:
            parts.append(f"({self.provider})")
        parts.append(self.message)
        return " ".join(parts)
    
    def __repr__(self) -> str:
        return (
            f"ProviderException("
            f"message={self.message!r}, "
            f"error_code={self.error_code!r}, "
            f"provider={self.provider!r})"
        )


# HTTP错误映射
HTTP_ERROR_MAP = {
    400: ("invalid_request_error", "请求格式错误或缺少必填参数"),
    401: ("invalid_request_error", "令牌认证失败"),
    403: ("permission_error", "没有权限访问此资源"),
    404: ("invalid_request_error", "请求的资源不存在"),
    429: ("rate_limit_error", "请求频率超出限制，请稍后再试"),
    500: ("api_error", "内部服务器错误"),
    503: ("api_error", "服务暂时不可用"),
}

# Grok错误码映射
GROK_STATUS_MAP = {
    "NO_AUTH_TOKEN": status.HTTP_401_UNAUTHORIZED,
    "INVALID_TOKEN": status.HTTP_401_UNAUTHORIZED,
    "HTTP_ERROR": status.HTTP_502_BAD_GATEWAY,
    "NETWORK_ERROR": status.HTTP_503_SERVICE_UNAVAILABLE,
    "JSON_ERROR": status.HTTP_502_BAD_GATEWAY,
    "API_ERROR": status.HTTP_502_BAD_GATEWAY,
    "STREAM_ERROR": status.HTTP_502_BAD_GATEWAY,
    "NO_RESPONSE": status.HTTP_502_BAD_GATEWAY,
    "TOKEN_SAVE_ERROR": status.HTTP_500_INTERNAL_SERVER_ERROR,
    "NO_AVAILABLE_TOKEN": status.HTTP_503_SERVICE_UNAVAILABLE,
}

GROK_TYPE_MAP = {
    "NO_AUTH_TOKEN": "authentication_error",
    "INVALID_TOKEN": "authentication_error",
    "HTTP_ERROR": "api_error",
    "NETWORK_ERROR": "api_error",
    "JSON_ERROR": "api_error",
    "API_ERROR": "api_error",
    "STREAM_ERROR": "api_error",
    "NO_RESPONSE": "api_error",
    "TOKEN_SAVE_ERROR": "api_error",
    "NO_AVAILABLE_TOKEN": "api_error",
}


class GrokApiException(Exception):
    """Grok API业务异常"""

    def __init__(self, message: str, error_code: str = None, details: dict = None, context: dict = None):
        self.message = message
        self.error_code = error_code
        self.details = details or {}
        self.context = context or {}
        super().__init__(self.message)


def build_error_response(message: str, error_type: str, code: str = None, param: str = None) -> dict:
    """构建OpenAI兼容的错误响应"""
    error = {"message": message, "type": error_type}
    
    if code:
        error["code"] = code
    if param:
        error["param"] = param

    return {"error": error}


async def http_exception_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    """处理HTTP异常"""
    error_type, default_msg = HTTP_ERROR_MAP.get(exc.status_code, ("api_error", str(exc.detail)))
    message = str(exc.detail) if exc.detail else default_msg

    return JSONResponse(
        status_code=exc.status_code,
        content=build_error_response(message, error_type)
    )


async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    """处理验证错误"""
    errors = exc.errors()
    param = errors[0]["loc"][-1] if errors and errors[0].get("loc") else None
    message = errors[0]["msg"] if errors and errors[0].get("msg") else "请求参数错误"

    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=build_error_response(message, "invalid_request_error", param=param)
    )


async def grok_api_exception_handler(_: Request, exc: GrokApiException) -> JSONResponse:
    """处理Grok API异常"""
    http_status = GROK_STATUS_MAP.get(exc.error_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
    error_type = GROK_TYPE_MAP.get(exc.error_code, "api_error")

    return JSONResponse(
        status_code=http_status,
        content=build_error_response(exc.message, error_type, exc.error_code)
    )


async def provider_exception_handler(_: Request, exc: ProviderException) -> JSONResponse:
    """
    处理 Provider 异常
    
    将 ProviderException 转换为标准化的 OpenAI 兼容错误响应。
    """
    return JSONResponse(
        status_code=exc.http_status,
        content=exc.to_dict()
    )


async def global_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    """处理未捕获异常"""
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=build_error_response("服务器遇到意外错误，请重试", "api_error")
    )


async def auth_exception_handler(_: Request, exc) -> JSONResponse:
    """
    处理认证异常
    
    返回 401 但不包含 WWW-Authenticate 头，避免触发浏览器密码保存提示框
    """
    return JSONResponse(
        status_code=status.HTTP_401_UNAUTHORIZED,
        content=build_error_response(exc.message, "authentication_error", exc.code),
        # 不设置 WWW-Authenticate 头，避免浏览器弹出密码保存框
    )


def register_exception_handlers(app) -> None:
    """注册异常处理器"""
    # 导入 AuthException (延迟导入避免循环依赖)
    from app.core.auth import AuthException
    
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(GrokApiException, grok_api_exception_handler)
    app.add_exception_handler(ProviderException, provider_exception_handler)
    app.add_exception_handler(AuthException, auth_exception_handler)
    app.add_exception_handler(Exception, global_exception_handler)