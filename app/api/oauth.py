"""OAuth API 路由

提供 Gemini OAuth 授权流程的 API 端点。

Requirements:
- 1.1: 启动 OAuth 授权流程
- 1.2: 处理 OAuth 回调
- 1.3: Token 交换
- 4.3: 手动刷新 Token
- 6.1, 6.2: 配置加载
- 6.4: 配置验证
"""

import os
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.core.config import setting
from app.core.logger import logger
from app.core.credential_storage import (
    CredentialRecord,
    CREDENTIAL_TYPE_OAUTH,
    CREDENTIAL_TYPE_OAUTH_WEB,
    CREDENTIAL_STATUS_ACTIVE,
    PROVIDER_GEMINI,
    PROVIDER_CLAUDE,
)
from app.services.oauth import (
    GeminiOAuthService,
    OAuthConfig,
    OAuthException,
    TokenCacheService,
    mask_token,
    ClaudeOAuthService,
    ClaudeOAuthConfig,
    ClaudeOAuthException,
)

# 复用 manage.py 中的会话验证
from app.api.admin.manage import verify_admin_session


router = APIRouter(prefix="/api/oauth", tags=["OAuth"])


# === 全局服务实例 ===

# OAuth 服务实例（延迟初始化）
_oauth_service: Optional[GeminiOAuthService] = None
_oauth_config: Optional[OAuthConfig] = None

# Claude OAuth 服务实例
_claude_oauth_service: Optional[ClaudeOAuthService] = None
_claude_oauth_config: Optional[ClaudeOAuthConfig] = None


def get_oauth_config() -> Optional[OAuthConfig]:
    """
    获取 OAuth 配置
    
    使用 Gemini CLI 官方 OAuth 凭证，无需用户配置。
    
    Requirements: 6.1, 6.2
    
    Returns:
        OAuthConfig（始终返回有效配置）
    """
    global _oauth_config
    
    if _oauth_config is not None:
        return _oauth_config
    
    # 使用 Gemini CLI 官方凭证（内置默认值）
    _oauth_config = OAuthConfig.get_default()
    
    logger.debug("[OAuth] 使用 Gemini CLI 官方 OAuth 凭证")
    
    return _oauth_config


def get_oauth_service() -> GeminiOAuthService:
    """
    获取 OAuth 服务实例
    
    Requirements: 6.3, 6.4
    
    Returns:
        GeminiOAuthService 实例
        
    Raises:
        HTTPException: OAuth 未配置时
    """
    global _oauth_service
    
    config = get_oauth_config()
    if config is None:
        raise HTTPException(
            status_code=503,
            detail={
                "error": "OAuth 未配置",
                "code": "OAUTH_NOT_CONFIGURED",
                "message": "请在配置文件中设置 oauth_client_id 和 oauth_client_secret"
            }
        )
    
    if _oauth_service is None:
        _oauth_service = GeminiOAuthService(config)
        logger.info("[OAuth] OAuth 服务初始化完成")
    
    return _oauth_service


def reset_oauth_service() -> None:
    """
    重置 OAuth 服务（用于配置热重载）
    """
    global _oauth_service, _oauth_config
    _oauth_service = None
    _oauth_config = None


def get_claude_oauth_config() -> ClaudeOAuthConfig:
    """
    获取 Claude OAuth 配置
    
    Returns:
        ClaudeOAuthConfig（始终返回有效配置）
    """
    global _claude_oauth_config
    
    if _claude_oauth_config is not None:
        return _claude_oauth_config
    
    _claude_oauth_config = ClaudeOAuthConfig.get_default()
    logger.debug("[OAuth] 使用 Claude OAuth 默认配置")
    
    return _claude_oauth_config


def get_claude_oauth_service() -> ClaudeOAuthService:
    """
    获取 Claude OAuth 服务实例
    
    Returns:
        ClaudeOAuthService 实例
    """
    global _claude_oauth_service
    
    config = get_claude_oauth_config()
    
    if _claude_oauth_service is None:
        _claude_oauth_service = ClaudeOAuthService(config)
        logger.info("[OAuth] Claude OAuth 服务初始化完成")
    
    return _claude_oauth_service


def reset_claude_oauth_service() -> None:
    """
    重置 Claude OAuth 服务（用于配置热重载）
    """
    global _claude_oauth_service, _claude_oauth_config
    _claude_oauth_service = None
    _claude_oauth_config = None


# === 请求/响应模型 ===

class OAuthStartResponse(BaseModel):
    """OAuth 启动响应"""
    success: bool
    auth_url: Optional[str] = None
    state: Optional[str] = None
    message: str = ""


class OAuthRefreshResponse(BaseModel):
    """OAuth 刷新响应"""
    success: bool
    expires_at: Optional[float] = None
    message: str = ""


class HealthCheckRequest(BaseModel):
    """健康检查请求"""
    credential_key: str
    provider: str = "gemini"


class HealthCheckResponse(BaseModel):
    """健康检查响应"""
    success: bool
    valid: bool = False
    message: str = ""
    error_type: Optional[str] = None
    error_code: Optional[str] = None


class OAuthConfigResponse(BaseModel):
    """OAuth 配置状态响应"""
    configured: bool
    message: str = ""


class ClaudeOAuthStartResponse(BaseModel):
    """Claude OAuth 启动响应"""
    success: bool
    auth_url: Optional[str] = None
    state: Optional[str] = None
    callback_port: Optional[int] = None
    callback_url: Optional[str] = None
    message: str = ""


class ClaudeOAuthExchangeRequest(BaseModel):
    """Claude OAuth 授权码交换请求"""
    code: str
    state: Optional[str] = None


class ClaudeOAuthExchangeResponse(BaseModel):
    """Claude OAuth 授权码交换响应"""
    success: bool
    credential_id: Optional[str] = None
    email: Optional[str] = None
    message: str = ""


# === API 端点 ===

@router.get("/gemini/config")
async def get_oauth_config_status() -> OAuthConfigResponse:
    """
    获取 OAuth 配置状态
    
    用于前端判断是否显示 OAuth 登录选项。
    
    Requirements: 6.3
    
    Returns:
        配置状态
    """
    config = get_oauth_config()
    if config is None or not config.is_configured():
        return OAuthConfigResponse(
            configured=False,
            message="OAuth 未配置，请设置 oauth_client_id 和 oauth_client_secret"
        )
    
    return OAuthConfigResponse(
        configured=True,
        message="OAuth 已配置"
    )


@router.post("/gemini/start", response_model=OAuthStartResponse)
async def start_gemini_oauth(
    _: bool = Depends(verify_admin_session)
) -> OAuthStartResponse:
    """
    启动 Gemini OAuth 流程
    
    生成授权 URL 并返回给前端，前端打开弹窗进行授权。
    
    Requirements: 1.1
    
    Returns:
        包含 auth_url 和 state 的响应
    """
    try:
        logger.debug("[OAuth] 启动 Gemini OAuth 流程")
        
        service = get_oauth_service()
        auth_url, state = service.generate_auth_url()
        
        logger.info(f"[OAuth] 生成授权 URL，state: {state[:8]}...")
        
        return OAuthStartResponse(
            success=True,
            auth_url=auth_url,
            state=state,
            message="授权 URL 生成成功"
        )
        
    except HTTPException:
        raise
    except OAuthException as e:
        logger.error(f"[OAuth] 启动 OAuth 失败: {e.message}")
        raise HTTPException(
            status_code=400,
            detail={"error": e.message, "code": e.error_code}
        )
    except Exception as e:
        logger.error(f"[OAuth] 启动 OAuth 异常: {e}")
        raise HTTPException(
            status_code=500,
            detail={"error": f"启动 OAuth 失败: {e}", "code": "OAUTH_START_ERROR"}
        )


@router.get("/gemini/callback", response_class=HTMLResponse)
async def gemini_oauth_callback(
    code: str = Query(..., description="授权码"),
    state: str = Query(..., description="状态参数"),
    error: Optional[str] = Query(None, description="错误码"),
    error_description: Optional[str] = Query(None, description="错误描述"),
) -> HTMLResponse:
    """
    处理 OAuth 回调
    
    Google 授权完成后重定向到此端点，处理授权码交换 Token。
    
    Requirements: 1.2, 1.3, 7.3
    
    Returns:
        HTML 页面，通知前端授权结果
    """
    try:
        # 检查是否有错误
        if error:
            error_msg = error_description or error
            logger.warning(f"[OAuth] 授权被拒绝: {error_msg}")
            return _render_callback_result(
                success=False,
                message=f"授权失败: {error_msg}",
                error_code="OAUTH_CANCELLED"
            )
        
        logger.debug(f"[OAuth] 处理回调，state: {state[:8]}...")
        
        service = get_oauth_service()
        
        # 处理回调，交换 Token
        token_info = await service.handle_callback(code, state)
        
        # 存储凭证
        credential_id = await _store_oauth_credential(token_info)
        
        logger.info(f"[OAuth] OAuth 授权成功，email: {token_info.email or 'unknown'}")
        
        return _render_callback_result(
            success=True,
            message="授权成功",
            credential_id=credential_id,
            email=token_info.email
        )
        
    except OAuthException as e:
        logger.error(f"[OAuth] 回调处理失败: {e.message}")
        return _render_callback_result(
            success=False,
            message=e.message,
            error_code=e.error_code
        )
    except Exception as e:
        logger.error(f"[OAuth] 回调处理异常: {e}")
        return _render_callback_result(
            success=False,
            message=f"处理失败: {e}",
            error_code="OAUTH_CALLBACK_ERROR"
        )


class OAuthExchangeRequest(BaseModel):
    """OAuth 授权码交换请求"""
    code: str
    state: Optional[str] = None


class OAuthExchangeResponse(BaseModel):
    """OAuth 授权码交换响应"""
    success: bool
    credential_id: Optional[str] = None
    email: Optional[str] = None
    message: str = ""


@router.post("/gemini/exchange", response_model=OAuthExchangeResponse)
async def exchange_gemini_code(
    request: OAuthExchangeRequest,
    _: bool = Depends(verify_admin_session)
) -> OAuthExchangeResponse:
    """
    用授权码交换 Token（手动提交授权码）
    
    用于 Gemini CLI 风格的 OAuth 流程，用户手动复制授权码提交。
    
    Requirements: 1.2, 1.3
    
    Args:
        request: 包含授权码和可选 state 的请求
        
    Returns:
        交换结果，包含凭证 ID 和用户邮箱
    """
    try:
        logger.debug(f"[OAuth] 交换授权码，state: {request.state[:8] if request.state else 'none'}...")
        
        service = get_oauth_service()
        
        # 如果没有提供 state，说明是手动复制授权码的流程
        # 需要从 pending states 中找到对应的 state
        state = request.state
        if not state:
            # 获取最近的 pending state
            if service._pending_states:
                # 取最新的一个
                state = list(service._pending_states.keys())[-1]
                logger.debug(f"[OAuth] 使用最近的 state: {state[:8]}...")
            else:
                raise OAuthException(
                    message="没有待处理的授权请求，请先获取授权 URL",
                    error_code="OAUTH_NO_PENDING_STATE"
                )
        
        # 处理回调，交换 Token
        token_info = await service.handle_callback(request.code, state)
        
        # 存储凭证
        credential_id = await _store_oauth_credential(token_info)
        
        logger.info(f"[OAuth] OAuth 授权码交换成功，email: {token_info.email or 'unknown'}")
        
        return OAuthExchangeResponse(
            success=True,
            credential_id=credential_id,
            email=token_info.email,
            message="授权成功"
        )
        
    except OAuthException as e:
        logger.error(f"[OAuth] 授权码交换失败: {e.message}")
        raise HTTPException(
            status_code=400,
            detail={"error": e.message, "code": e.error_code}
        )
    except Exception as e:
        logger.error(f"[OAuth] 授权码交换异常: {e}")
        raise HTTPException(
            status_code=500,
            detail={"error": f"授权码交换失败: {e}", "code": "OAUTH_EXCHANGE_ERROR"}
        )


@router.post("/gemini/refresh/{credential_key:path}", response_model=OAuthRefreshResponse)
async def refresh_gemini_token(
    credential_key: str,
    _: bool = Depends(verify_admin_session)
) -> OAuthRefreshResponse:
    """
    手动刷新 Token
    
    触发指定凭证的 Token 刷新。
    
    Requirements: 4.3
    
    Args:
        credential_key: 凭证 key (refresh_token)
        
    Returns:
        刷新结果
    """
    try:
        logger.debug(f"[OAuth] 手动刷新 Token: {mask_token(credential_key)}")
        
        service = get_oauth_service()
        token_cache = TokenCacheService.get_instance()
        
        # 刷新 Token
        token_info = await service.refresh_token(credential_key)
        
        # 更新缓存
        await token_cache.set_token(credential_key, token_info)
        
        logger.info(f"[OAuth] Token 刷新成功: {mask_token(credential_key)}")
        
        return OAuthRefreshResponse(
            success=True,
            expires_at=token_info.expires_at,
            message="Token 刷新成功"
        )
        
    except HTTPException:
        raise
    except OAuthException as e:
        logger.error(f"[OAuth] Token 刷新失败: {e.message}")
        
        # 如果是永久性错误，更新凭证状态
        if e.details.get("is_permanent"):
            await _mark_credential_invalid(credential_key)
        
        raise HTTPException(
            status_code=400,
            detail={"error": e.message, "code": e.error_code}
        )
    except Exception as e:
        logger.error(f"[OAuth] Token 刷新异常: {e}")
        raise HTTPException(
            status_code=500,
            detail={"error": f"刷新失败: {e}", "code": "OAUTH_REFRESH_ERROR"}
        )


@router.post("/credentials/health-check", response_model=HealthCheckResponse)
async def health_check_credential(
    request: HealthCheckRequest,
    _: bool = Depends(verify_admin_session)
) -> HealthCheckResponse:
    """
    健康检查 OAuth 凭证
    
    通过测试 API 调用验证 OAuth 凭证是否有效。
    
    Requirements: 5.3
    
    Args:
        request: 健康检查请求，包含 credential_key 和 provider
        
    Returns:
        健康检查结果
    """
    try:
        logger.debug(f"[OAuth] 健康检查凭证: {mask_token(request.credential_key)}")
        
        token_cache = TokenCacheService.get_instance()
        
        # 获取 access_token
        access_token = await token_cache.get_token(request.credential_key)
        
        if not access_token:
            # Token 获取失败，记录失败
            failure_count = token_cache.record_failed_call(request.credential_key)
            
            # 检查是否需要标记凭证失效
            if failure_count >= 3:
                await _mark_credential_rate_limited_or_invalid(
                    request.credential_key, 
                    "refresh_failed"
                )
            
            return HealthCheckResponse(
                success=False,
                valid=False,
                message="无法获取有效的 access_token",
                error_type="token_refresh_failed",
                error_code="TOKEN_REFRESH_FAILED"
            )
        
        # 执行测试 API 调用
        is_valid, error_type, error_message = await _test_gemini_api_call(access_token)
        
        if is_valid:
            # 记录成功调用
            token_cache.record_successful_call(request.credential_key)
            
            # 重置凭证状态为 active（如果之前是限流或失效状态）
            await _reset_credential_status(request.credential_key)
            
            logger.info(f"[OAuth] 健康检查通过: {mask_token(request.credential_key)}")
            
            return HealthCheckResponse(
                success=True,
                valid=True,
                message="凭证有效"
            )
        else:
            # 记录失败调用
            failure_count = token_cache.record_failed_call(request.credential_key)
            
            # 检查是否需要更新凭证状态
            if failure_count >= 3:
                await _mark_credential_rate_limited_or_invalid(
                    request.credential_key, 
                    error_type
                )
            
            logger.warning(f"[OAuth] 健康检查失败: {mask_token(request.credential_key)}, 错误: {error_message}")
            
            return HealthCheckResponse(
                success=False,
                valid=False,
                message=error_message,
                error_type=error_type,
                error_code=error_type.upper() if error_type else "UNKNOWN_ERROR"
            )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[OAuth] 健康检查异常: {e}")
        raise HTTPException(
            status_code=500,
            detail={"error": f"健康检查失败: {e}", "code": "HEALTH_CHECK_ERROR"}
        )


# === Claude OAuth API 端点 ===

@router.get("/claude/config")
async def get_claude_oauth_config_status() -> OAuthConfigResponse:
    """
    获取 Claude OAuth 配置状态
    
    用于前端判断是否显示 Claude OAuth 登录选项。
    
    Returns:
        配置状态
    """
    config = get_claude_oauth_config()
    if config is None or not config.is_configured():
        return OAuthConfigResponse(
            configured=False,
            message="Claude OAuth 未配置"
        )
    
    return OAuthConfigResponse(
        configured=True,
        message="Claude OAuth 已配置"
    )


@router.post("/claude/start", response_model=ClaudeOAuthStartResponse)
async def start_claude_oauth(
    _: bool = Depends(verify_admin_session)
) -> ClaudeOAuthStartResponse:
    """
    启动 Claude OAuth 流程
    
    生成授权 URL 并启动本地回调服务器。
    使用动态端口绑定（54545-54555）。
    
    Returns:
        包含 auth_url、state、callback_port 和 callback_url 的响应
    """
    try:
        logger.debug("[OAuth] 启动 Claude OAuth 流程")
        
        service = get_claude_oauth_service()
        
        # 启动完整的 OAuth 流程（生成 URL + 启动回调服务器）
        auth_url, state, port = await service.start_oauth_flow()
        callback_url = service.config.get_redirect_uri(port)
        
        logger.info(f"[OAuth] Claude 生成授权 URL，state: {state[:8]}..., port: {port}")
        
        return ClaudeOAuthStartResponse(
            success=True,
            auth_url=auth_url,
            state=state,
            callback_port=port,
            callback_url=callback_url,
            message="授权 URL 生成成功，回调服务器已启动"
        )
        
    except ClaudeOAuthException as e:
        logger.error(f"[OAuth] 启动 Claude OAuth 失败: {e.message}")
        raise HTTPException(
            status_code=400,
            detail={"error": e.message, "code": e.error_code}
        )
    except Exception as e:
        logger.error(f"[OAuth] 启动 Claude OAuth 异常: {e}")
        raise HTTPException(
            status_code=500,
            detail={"error": f"启动 OAuth 失败: {e}", "code": "OAUTH_START_ERROR"}
        )


class ClaudeOAuthWaitRequest(BaseModel):
    """Claude OAuth 等待请求"""
    state: str
    callback_port: int
    timeout: Optional[int] = 300  # 默认 5 分钟


class ClaudeOAuthWaitResponse(BaseModel):
    """Claude OAuth 等待响应"""
    success: bool
    completed: bool = False
    credential_id: Optional[str] = None
    email: Optional[str] = None
    message: str = ""
    error_code: Optional[str] = None


@router.post("/claude/wait", response_model=ClaudeOAuthWaitResponse)
async def wait_claude_oauth(
    request: ClaudeOAuthWaitRequest,
    _: bool = Depends(verify_admin_session)
) -> ClaudeOAuthWaitResponse:
    """
    等待 Claude OAuth 完成
    
    等待用户完成授权，自动接收回调并交换 Token。
    
    Args:
        request: 包含 state 和 callback_port 的请求
        
    Returns:
        OAuth 完成结果
    """
    try:
        logger.debug(f"[OAuth] 等待 Claude OAuth 完成，state: {request.state[:8]}...")
        
        service = get_claude_oauth_service()
        
        # 等待回调并完成 OAuth 流程
        token_info = await service.complete_oauth_flow(
            state=request.state,
            port=request.callback_port,
            timeout=request.timeout
        )
        
        # 存储凭证
        credential_id = await _store_claude_oauth_credential(token_info)
        
        logger.info(f"[OAuth] Claude OAuth 完成，email: {token_info.email or 'unknown'}")
        
        return ClaudeOAuthWaitResponse(
            success=True,
            completed=True,
            credential_id=credential_id,
            email=token_info.email,
            message="授权成功"
        )
        
    except ClaudeOAuthException as e:
        logger.error(f"[OAuth] Claude OAuth 等待失败: {e.message}")
        
        # 尝试停止回调服务器
        try:
            service = get_claude_oauth_service()
            await service.stop_callback_server(request.callback_port)
        except Exception:
            pass
        
        return ClaudeOAuthWaitResponse(
            success=False,
            completed=False,
            message=e.message,
            error_code=e.error_code
        )
    except Exception as e:
        logger.error(f"[OAuth] Claude OAuth 等待异常: {e}")
        
        # 尝试停止回调服务器
        try:
            service = get_claude_oauth_service()
            await service.stop_callback_server(request.callback_port)
        except Exception:
            pass
        
        raise HTTPException(
            status_code=500,
            detail={"error": f"等待 OAuth 完成失败: {e}", "code": "OAUTH_WAIT_ERROR"}
        )


@router.post("/claude/cancel")
async def cancel_claude_oauth(
    state: str = Query(..., description="OAuth state"),
    callback_port: int = Query(..., description="回调服务器端口"),
    _: bool = Depends(verify_admin_session)
) -> Dict[str, Any]:
    """
    取消 Claude OAuth 流程
    
    停止回调服务器并清理状态。
    
    Args:
        state: OAuth state 参数
        callback_port: 回调服务器端口
        
    Returns:
        取消结果
    """
    try:
        logger.debug(f"[OAuth] 取消 Claude OAuth，state: {state[:8]}...")
        
        service = get_claude_oauth_service()
        
        # 停止回调服务器
        await service.stop_callback_server(callback_port)
        
        # 清理 pending state
        if state in service._pending_states:
            del service._pending_states[state]
        
        # 清理 callback future
        if state in service._callback_futures:
            future = service._callback_futures.pop(state)
            if not future.done():
                future.cancel()
        
        logger.info(f"[OAuth] Claude OAuth 已取消，state: {state[:8]}...")
        
        return {"success": True, "message": "OAuth 流程已取消"}
        
    except Exception as e:
        logger.error(f"[OAuth] 取消 Claude OAuth 异常: {e}")
        return {"success": False, "message": f"取消失败: {e}"}


@router.get("/claude/callback", response_class=HTMLResponse)
async def claude_oauth_callback(
    code: str = Query(None, description="授权码"),
    state: str = Query(None, description="状态参数"),
    error: Optional[str] = Query(None, description="错误码"),
    error_description: Optional[str] = Query(None, description="错误描述"),
) -> HTMLResponse:
    """
    处理 Claude OAuth 回调
    
    Claude 授权完成后重定向到此端点，处理授权码交换 Token。
    回调路径: /oauth/callback
    
    Returns:
        HTML 页面，通知前端授权结果
    """
    try:
        # 检查是否有错误
        if error:
            error_msg = error_description or error
            logger.warning(f"[OAuth] Claude 授权被拒绝: {error_msg}")
            return _render_claude_callback_result(
                success=False,
                message=f"授权失败: {error_msg}",
                error_code="OAUTH_CANCELLED"
            )
        
        if not code or not state:
            return _render_claude_callback_result(
                success=False,
                message="缺少必要参数",
                error_code="OAUTH_MISSING_PARAMS"
            )
        
        logger.debug(f"[OAuth] 处理 Claude 回调，state: {state[:8]}...")
        
        service = get_claude_oauth_service()
        
        # 处理回调，交换 Token
        token_info = await service.handle_callback(code, state)
        
        # 存储凭证
        credential_id = await _store_claude_oauth_credential(token_info)
        
        logger.info(f"[OAuth] Claude OAuth 授权成功，email: {token_info.email or 'unknown'}")
        
        return _render_claude_callback_result(
            success=True,
            message="授权成功",
            credential_id=credential_id,
            email=token_info.email
        )
        
    except ClaudeOAuthException as e:
        logger.error(f"[OAuth] Claude 回调处理失败: {e.message}")
        return _render_claude_callback_result(
            success=False,
            message=e.message,
            error_code=e.error_code
        )
    except Exception as e:
        logger.error(f"[OAuth] Claude 回调处理异常: {e}")
        return _render_claude_callback_result(
            success=False,
            message=f"处理失败: {e}",
            error_code="OAUTH_CALLBACK_ERROR"
        )


@router.post("/claude/exchange", response_model=ClaudeOAuthExchangeResponse)
async def exchange_claude_code(
    request: ClaudeOAuthExchangeRequest,
    _: bool = Depends(verify_admin_session)
) -> ClaudeOAuthExchangeResponse:
    """
    用授权码交换 Token（Claude OAuth）
    
    Args:
        request: 包含授权码和可选 state 的请求
        
    Returns:
        交换结果，包含凭证 ID 和用户邮箱
    """
    try:
        logger.debug(f"[OAuth] Claude 交换授权码，state: {request.state[:8] if request.state else 'none'}...")
        
        service = get_claude_oauth_service()
        
        # 如果没有提供 state，从 pending states 中找到对应的 state
        state = request.state
        if not state:
            if service._pending_states:
                state = list(service._pending_states.keys())[-1]
                logger.debug(f"[OAuth] 使用最近的 state: {state[:8]}...")
            else:
                raise ClaudeOAuthException(
                    message="没有待处理的授权请求，请先获取授权 URL",
                    error_code="OAUTH_NO_PENDING_STATE"
                )
        
        # 处理回调，交换 Token
        token_info = await service.handle_callback(request.code, state)
        
        # 存储凭证
        credential_id = await _store_claude_oauth_credential(token_info)
        
        logger.info(f"[OAuth] Claude OAuth 授权码交换成功，email: {token_info.email or 'unknown'}")
        
        return ClaudeOAuthExchangeResponse(
            success=True,
            credential_id=credential_id,
            email=token_info.email,
            message="授权成功"
        )
        
    except ClaudeOAuthException as e:
        logger.error(f"[OAuth] Claude 授权码交换失败: {e.message}")
        raise HTTPException(
            status_code=400,
            detail={"error": e.message, "code": e.error_code}
        )
    except Exception as e:
        logger.error(f"[OAuth] Claude 授权码交换异常: {e}")
        raise HTTPException(
            status_code=500,
            detail={"error": f"授权码交换失败: {e}", "code": "OAUTH_EXCHANGE_ERROR"}
        )


@router.post("/claude/refresh/{credential_key:path}", response_model=OAuthRefreshResponse)
async def refresh_claude_token(
    credential_key: str,
    _: bool = Depends(verify_admin_session)
) -> OAuthRefreshResponse:
    """
    手动刷新 Claude Token
    
    触发指定凭证的 Token 刷新。
    
    Args:
        credential_key: 凭证 key (refresh_token)
        
    Returns:
        刷新结果
    """
    try:
        logger.debug(f"[OAuth] 手动刷新 Claude Token: {mask_token(credential_key)}")
        
        service = get_claude_oauth_service()
        token_cache = TokenCacheService.get_instance()
        
        # 刷新 Token（带重试）
        token_info = await service.refresh_token_with_retry(credential_key)
        
        # 更新缓存（需要转换为 Gemini TokenInfo 格式）
        from app.services.oauth.gemini import TokenInfo
        gemini_token_info = TokenInfo(
            access_token=token_info.access_token,
            refresh_token=token_info.refresh_token,
            expires_at=token_info.expires_at,
            email=token_info.email,
            token_type=token_info.token_type,
        )
        await token_cache.set_token(credential_key, gemini_token_info)
        
        logger.info(f"[OAuth] Claude Token 刷新成功: {mask_token(credential_key)}")
        
        return OAuthRefreshResponse(
            success=True,
            expires_at=token_info.expires_at,
            message="Token 刷新成功"
        )
        
    except ClaudeOAuthException as e:
        logger.error(f"[OAuth] Claude Token 刷新失败: {e.message}")
        
        # 如果是永久性错误，更新凭证状态
        if e.details.get("is_permanent"):
            await _mark_claude_credential_invalid(credential_key)
        
        raise HTTPException(
            status_code=400,
            detail={"error": e.message, "code": e.error_code}
        )
    except Exception as e:
        logger.error(f"[OAuth] Claude Token 刷新异常: {e}")
        raise HTTPException(
            status_code=500,
            detail={"error": f"刷新失败: {e}", "code": "OAUTH_REFRESH_ERROR"}
        )


# === 辅助函数 ===

async def _store_oauth_credential(token_info) -> str:
    """
    存储 OAuth 凭证
    
    Requirements: 1.4, 1.6
    
    Args:
        token_info: TokenInfo 对象
        
    Returns:
        凭证 ID（credential_key）
    """
    from app.core.credential_manager import credential_manager as storage_manager
    
    storage = storage_manager.get_storage()
    
    # 创建凭证记录
    record = CredentialRecord.create_oauth_credential(
        provider=PROVIDER_GEMINI,
        refresh_token=token_info.refresh_token,
        email=token_info.email,
        note=f"OAuth 授权 - {token_info.email or 'unknown'}",
    )
    
    # 检查是否已存在相同的凭证
    existing = await storage.get_by_key(
        PROVIDER_GEMINI, 
        CREDENTIAL_TYPE_OAUTH, 
        token_info.refresh_token
    )
    
    if existing:
        # 更新现有凭证的账号信息
        await storage.update_account(
            PROVIDER_GEMINI,
            CREDENTIAL_TYPE_OAUTH,
            token_info.refresh_token,
            token_info.email or ""
        )
        logger.debug(f"[OAuth] 更新现有凭证: {mask_token(token_info.refresh_token)}")
    else:
        # 添加新凭证
        await storage.add(record)
        logger.debug(f"[OAuth] 添加新凭证: {mask_token(token_info.refresh_token)}")
    
    # 缓存 Token
    token_cache = TokenCacheService.get_instance()
    await token_cache.set_token(token_info.refresh_token, token_info)
    
    logger.debug(f"[OAuth] 凭证存储成功: {mask_token(token_info.refresh_token)}")
    
    return token_info.refresh_token


async def _mark_credential_invalid(credential_key: str) -> None:
    """
    标记凭证为失效
    
    Requirements: 2.5
    
    Args:
        credential_key: 凭证 key
    """
    from app.core.credential_manager import credential_manager as storage_manager
    
    try:
        storage = storage_manager.get_storage()
        await storage.update_status(
            PROVIDER_GEMINI,
            CREDENTIAL_TYPE_OAUTH,
            credential_key,
            "失效"
        )
        logger.info(f"[OAuth] 凭证已标记为失效: {mask_token(credential_key)}")
    except Exception as e:
        logger.error(f"[OAuth] 标记凭证失效失败: {e}")


async def _mark_credential_rate_limited_or_invalid(
    credential_key: str, 
    error_type: str
) -> None:
    """
    根据错误类型标记凭证为限流中或失效
    
    Requirements: 5.2
    
    Args:
        credential_key: 凭证 key
        error_type: 错误类型
    """
    from app.core.credential_manager import credential_manager as storage_manager
    
    try:
        storage = storage_manager.get_storage()
        
        # 根据错误类型决定状态
        if error_type in ("rate_limited", "quota_exceeded"):
            status = "限流中"
        else:
            status = "失效"
        
        await storage.update_status(
            PROVIDER_GEMINI,
            CREDENTIAL_TYPE_OAUTH,
            credential_key,
            status
        )
        logger.info(f"[OAuth] 凭证已标记为 {status}: {mask_token(credential_key)}")
    except Exception as e:
        logger.error(f"[OAuth] 标记凭证状态失败: {e}")


async def _reset_credential_status(credential_key: str) -> None:
    """
    重置凭证状态为 active
    
    Requirements: 5.3
    
    Args:
        credential_key: 凭证 key
    """
    from app.core.credential_manager import credential_manager as storage_manager
    
    try:
        storage = storage_manager.get_storage()
        
        # 获取当前凭证状态
        credential = await storage.get_by_key(
            PROVIDER_GEMINI,
            CREDENTIAL_TYPE_OAUTH,
            credential_key
        )
        
        # 只有当状态不是 active 时才更新
        if credential and credential.status != CREDENTIAL_STATUS_ACTIVE:
            await storage.update_status(
                PROVIDER_GEMINI,
                CREDENTIAL_TYPE_OAUTH,
                credential_key,
                CREDENTIAL_STATUS_ACTIVE
            )
            logger.info(f"[OAuth] 凭证状态已重置为 active: {mask_token(credential_key)}")
    except Exception as e:
        logger.error(f"[OAuth] 重置凭证状态失败: {e}")


async def _test_gemini_api_call(access_token: str) -> tuple:
    """
    执行测试 API 调用验证 OAuth Token 有效性
    
    Requirements: 5.3
    
    Args:
        access_token: OAuth access_token
        
    Returns:
        (is_valid, error_type, error_message) 元组
    """
    import httpx
    
    try:
        # 使用 models 列表端点进行测试（轻量级，不消耗配额）
        url = "https://generativelanguage.googleapis.com/v1beta/models"
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }
        
        async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=5.0)) as client:
            response = await client.get(url, headers=headers)
            
            if response.status_code == 200:
                return (True, None, None)
            elif response.status_code == 401:
                return (False, "auth_failed", "认证失败，Token 可能已过期或无效")
            elif response.status_code == 403:
                return (False, "permission_denied", "权限被拒绝，可能需要重新授权")
            elif response.status_code == 429:
                return (False, "rate_limited", "请求被限流，请稍后重试")
            else:
                try:
                    error_data = response.json()
                    error_message = error_data.get("error", {}).get("message", f"HTTP {response.status_code}")
                except Exception:
                    error_message = f"HTTP {response.status_code}"
                return (False, "api_error", error_message)
                
    except httpx.TimeoutException:
        return (False, "timeout", "请求超时")
    except httpx.RequestError as e:
        return (False, "network_error", f"网络错误: {e}")
    except Exception as e:
        return (False, "unknown_error", f"未知错误: {e}")


def _render_callback_result(
    success: bool,
    message: str,
    error_code: Optional[str] = None,
    credential_id: Optional[str] = None,
    email: Optional[str] = None,
) -> HTMLResponse:
    """
    渲染回调结果 HTML 页面
    
    页面会通过 postMessage 通知父窗口授权结果。
    
    Args:
        success: 是否成功
        message: 消息
        error_code: 错误码
        credential_id: 凭证 ID
        email: 用户邮箱
        
    Returns:
        HTMLResponse
    """
    # 构建结果数据
    result_data = {
        "success": success,
        "message": message,
    }
    if error_code:
        result_data["error_code"] = error_code
    if credential_id:
        result_data["credential_id"] = credential_id
    if email:
        result_data["email"] = email
    
    # 转换为 JSON 字符串
    import json
    result_json = json.dumps(result_data, ensure_ascii=False)
    
    # 根据结果选择样式
    status_class = "success" if success else "error"
    status_icon = "✓" if success else "✗"
    
    html_content = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>OAuth 授权结果</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 20px;
        }}
        .container {{
            background: white;
            border-radius: 16px;
            padding: 40px;
            max-width: 400px;
            width: 100%;
            text-align: center;
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
        }}
        .icon {{
            width: 80px;
            height: 80px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            margin: 0 auto 24px;
            font-size: 40px;
        }}
        .icon.success {{
            background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%);
            color: white;
        }}
        .icon.error {{
            background: linear-gradient(135deg, #eb3349 0%, #f45c43 100%);
            color: white;
        }}
        h1 {{
            font-size: 24px;
            color: #333;
            margin-bottom: 12px;
        }}
        .message {{
            color: #666;
            font-size: 16px;
            line-height: 1.5;
            margin-bottom: 24px;
        }}
        .email {{
            background: #f5f5f5;
            padding: 12px 20px;
            border-radius: 8px;
            color: #333;
            font-size: 14px;
            margin-bottom: 24px;
        }}
        .hint {{
            color: #999;
            font-size: 14px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="icon {status_class}">{status_icon}</div>
        <h1>{'授权成功' if success else '授权失败'}</h1>
        <p class="message">{message}</p>
        {f'<div class="email">账号: {email}</div>' if email else ''}
        <p class="hint">此窗口将自动关闭...</p>
    </div>
    
    <script>
        // 通知父窗口授权结果
        const result = {result_json};
        
        // 尝试通过 postMessage 通知父窗口
        if (window.opener) {{
            window.opener.postMessage({{
                type: 'oauth_callback',
                ...result
            }}, '*');
        }}
        
        // 3 秒后自动关闭窗口
        setTimeout(() => {{
            window.close();
        }}, 3000);
    </script>
</body>
</html>
"""

    return HTMLResponse(content=html_content, status_code=200)


# === Gemini Web OAuth API 端点 (基于 Cookie) ===

class GeminiWebOAuthExchangeRequest(BaseModel):
    """Gemini Web OAuth Cookie 提交请求"""
    cookie: str
    account: Optional[str] = None
    credential_type: str = "oauth-web-c"  # 默认消费者版，支持 oauth-web-b (商业版) 和 oauth-web-c (消费者版)
    model_ids: Optional[Dict[str, str]] = None  # 可选的模型 ID 配置 {"flash": "xxx", "pro": "xxx", "thinking": "xxx"}
    # 商业版专用字段
    csesidx: Optional[str] = None  # 商业版必需：会话索引
    config_id: Optional[str] = None  # 商业版必需：配置 ID


class GeminiWebOAuthExchangeResponse(BaseModel):
    """Gemini Web OAuth Cookie 交换响应"""
    success: bool
    credential_id: Optional[str] = None
    email: Optional[str] = None
    models: Optional[List[str]] = None
    version: Optional[str] = None  # 版本信息 (business/consumer)
    message: str = ""


@router.post("/gemini/start-web", response_model=OAuthStartResponse)
async def start_gemini_web_oauth(
    _: bool = Depends(verify_admin_session)
) -> OAuthStartResponse:
    """
    启动 Gemini Web OAuth 流程

    这是基于 Cookie 的授权方式，不需要生成授权 URL。
    返回说明信息，指导用户如何获取 Cookie。

    Returns:
        包含说明信息的响应
    """
    logger.debug("[OAuth] 启动 Gemini Web OAuth 流程")

    # Cookie 方式不需要生成授权 URL，直接返回说明
    return OAuthStartResponse(
        success=True,
        auth_url=None,
        state=None,
        message="请从浏览器复制 Gemini 网站的 Cookie，确保包含 __Secure-1PSID 字段"
    )


@router.post("/gemini/exchange-web", response_model=GeminiWebOAuthExchangeResponse)
async def exchange_gemini_web_cookie(
    request: GeminiWebOAuthExchangeRequest,
    _: bool = Depends(verify_admin_session)
) -> GeminiWebOAuthExchangeResponse:
    """
    使用 Cookie 创建 Gemini Web 凭证

    验证用户提供的 Cookie，从 Gemini 页面获取 Token，并存储凭证。
    
    支持两种凭证类型：
    - oauth-web-b: 商业版 (business.gemini.google) - 需要额外提供 csesidx 和 config_id
    - oauth-web-c: 消费者版 (gemini.google.com)

    Args:
        request: 包含 Cookie、可选账号和凭证类型的请求

    Returns:
        交换结果，包含凭证 ID 和可用模型列表
    """
    from app.services.oauth.gemini_web import (
        get_gemini_web_service_by_credential_type,
        GeminiWebOAuthException,
        mask_cookie,
    )

    try:
        # 验证凭证类型
        valid_types = ["oauth-web-b", "oauth-web-c"]
        credential_type = request.credential_type
        if credential_type not in valid_types:
            raise HTTPException(
                status_code=400,
                detail={"error": f"无效的凭证类型: {credential_type}，有效类型: {valid_types}", "code": "INVALID_CREDENTIAL_TYPE"}
            )
        
        version_name = "商业版" if credential_type == "oauth-web-b" else "消费者版"
        logger.info(f"[OAuth] Gemini Web 凭证交换，account: {request.account or 'unknown'}，版本: {version_name}")

        # 商业版需要特殊处理
        if credential_type == "oauth-web-b":
            # 验证商业版必需字段
            if not request.csesidx or not request.config_id:
                raise HTTPException(
                    status_code=400,
                    detail={
                        "error": "商业版凭证需要提供 csesidx 和 config_id 参数",
                        "code": "MISSING_BUSINESS_PARAMS"
                    }
                )
            
            # 从 cookie 中提取 __Secure-C_SES 和 __Host-C_OSES
            secure_c_ses = ""
            host_c_oses = ""
            for item in request.cookie.split(";"):
                item = item.strip()
                if "=" in item:
                    key, value = item.split("=", 1)
                    key = key.strip()
                    value = value.strip()
                    if key == "__Secure-C_SES":
                        secure_c_ses = value
                    elif key == "__Host-C_OSES":
                        host_c_oses = value
            
            if not secure_c_ses:
                raise HTTPException(
                    status_code=400,
                    detail={
                        "error": "Cookie 中缺少 __Secure-C_SES 字段",
                        "code": "MISSING_SECURE_C_SES"
                    }
                )
            
            # 构建商业版凭证数据
            credential_data = {
                "SECURE_C_SES": secure_c_ses,
                "HOST_C_OSES": host_c_oses,
                "CSESIDX": request.csesidx,
                "CONFIG_ID": request.config_id,
                "FULL_COOKIE": request.cookie,
                "VERSION": "business",
            }
            
            # 直接存储商业版凭证（不需要验证 SNLM0E）
            credential_id = await _store_gemini_business_credential(
                credential_data=credential_data,
                account=request.account,
            )
            
            logger.info(f"[OAuth] Gemini 商业版凭证创建成功，account: {request.account or 'unknown'}")
            
            return GeminiWebOAuthExchangeResponse(
                success=True,
                credential_id=credential_id,
                email=request.account,
                models=["gemini-2.5-flash", "gemini-2.5-pro", "gemini-3-flash-preview", "gemini-3-pro-preview"],
                version="business",
                message="商业版凭证创建成功"
            )

        # 消费者版使用原有逻辑
        # 根据凭证类型获取对应的服务
        service = get_gemini_web_service_by_credential_type(credential_type)

        # 验证并创建凭证
        credential = await service.validate_and_create_credential(
            cookie_str=request.cookie,
            account=request.account,
        )

        # 如果用户提供了自定义模型 ID，覆盖自动获取的值
        if request.model_ids:
            for key, value in request.model_ids.items():
                if value:  # 只更新非空值
                    credential.model_ids[key] = value

        # 存储凭证（使用指定的凭证类型）
        credential_id = await _store_gemini_web_credential(credential, credential_type)

        logger.info(f"[OAuth] Gemini Web 凭证创建成功，account: {request.account or 'unknown'}，版本: {version_name}")

        return GeminiWebOAuthExchangeResponse(
            success=True,
            credential_id=credential_id,
            email=request.account,
            models=credential.models,
            version=credential.version.value if hasattr(credential.version, 'value') else str(credential.version),
            message="凭证创建成功"
        )

    except GeminiWebOAuthException as e:
        logger.error(f"[OAuth] Gemini Web 凭证交换失败: {e.message}")
        raise HTTPException(
            status_code=400,
            detail={"error": e.message, "code": e.error_code}
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[OAuth] Gemini Web 凭证交换异常: {e}")
        raise HTTPException(
            status_code=500,
            detail={"error": f"凭证交换失败: {e}", "code": "GEMINI_WEB_EXCHANGE_ERROR"}
        )


@router.post("/gemini/refresh-web/{credential_key:path}", response_model=OAuthRefreshResponse)
async def refresh_gemini_web_token(
    credential_key: str,
    _: bool = Depends(verify_admin_session)
) -> OAuthRefreshResponse:
    """
    刷新 Gemini Web Token

    重新从 Gemini 页面获取 SNlM0e Token。

    Args:
        credential_key: 凭证 key (SECURE_1PSID)

    Returns:
        刷新结果
    """
    from app.services.oauth.gemini_web import (
        get_gemini_web_service,
        GeminiWebCredential,
        GeminiWebOAuthException,
        mask_cookie,
    )
    from app.core.credential_manager import credential_manager as storage_manager

    try:
        logger.debug(f"[OAuth] 刷新 Gemini Web Token: {mask_cookie(credential_key)}")

        storage = storage_manager.get_storage()

        # 获取现有凭证
        record = await storage.get_by_key(
            PROVIDER_GEMINI,
            CREDENTIAL_TYPE_OAUTH_WEB,
            credential_key
        )

        if not record:
            raise HTTPException(
                status_code=404,
                detail={"error": "凭证不存在", "code": "CREDENTIAL_NOT_FOUND"}
            )

        # 从凭证元数据中恢复 Cookie
        import json
        credential_data = json.loads(record.note) if record.note.startswith("{") else {}

        if not credential_data.get("FULL_COOKIE"):
            raise HTTPException(
                status_code=400,
                detail={"error": "凭证数据不完整，无法刷新", "code": "INCOMPLETE_CREDENTIAL"}
            )

        # 创建凭证对象
        credential = GeminiWebCredential.from_dict(credential_data)

        # 刷新 Token
        service = get_gemini_web_service()
        credential = await service.refresh_tokens(credential)

        # 更新存储的凭证数据
        await storage.update_note(
            PROVIDER_GEMINI,
            CREDENTIAL_TYPE_OAUTH_WEB,
            credential_key,
            json.dumps(credential.to_dict(), ensure_ascii=False)
        )

        logger.info(f"[OAuth] Gemini Web Token 刷新成功")

        return OAuthRefreshResponse(
            success=True,
            expires_at=None,  # Cookie 方式没有明确的过期时间
            message="Token 刷新成功"
        )

    except HTTPException:
        raise
    except GeminiWebOAuthException as e:
        logger.error(f"[OAuth] Gemini Web Token 刷新失败: {e.message}")

        # 标记凭证为失效
        await _mark_gemini_web_credential_invalid(credential_key)

        raise HTTPException(
            status_code=400,
            detail={"error": e.message, "code": e.error_code}
        )
    except Exception as e:
        logger.error(f"[OAuth] Gemini Web Token 刷新异常: {e}")
        raise HTTPException(
            status_code=500,
            detail={"error": f"刷新失败: {e}", "code": "GEMINI_WEB_REFRESH_ERROR"}
        )


# === Gemini Web OAuth 辅助函数 ===

async def _store_gemini_business_credential(credential_data: dict, account: str = None) -> str:
    """
    存储 Gemini 商业版凭证

    Args:
        credential_data: 凭证数据字典，包含 SECURE_C_SES, CSESIDX, CONFIG_ID 等
        account: 账号名称

    Returns:
        凭证 ID（SECURE_C_SES）
    """
    from app.core.credential_manager import credential_manager as storage_manager
    from app.core.credential_storage import CREDENTIAL_TYPE_OAUTH_WEB_B
    import json

    storage = storage_manager.get_storage()

    # 使用 SECURE_C_SES 作为凭证 key
    credential_key = credential_data.get("SECURE_C_SES", "")
    
    if not credential_key:
        raise ValueError("凭证数据中缺少 SECURE_C_SES")

    # 将凭证数据存储在 note 字段中（JSON 格式）
    note_data = json.dumps(credential_data, ensure_ascii=False)

    # 创建凭证记录
    record = CredentialRecord(
        provider=PROVIDER_GEMINI,
        credential_type=CREDENTIAL_TYPE_OAUTH_WEB_B,
        credential_key=credential_key,
        account=account or "",
        status=CREDENTIAL_STATUS_ACTIVE,
        tags=[],
        note=note_data,
        remaining_queries=-1,
        heavy_remaining_queries=-1,
        failed_count=0,
    )

    # 检查是否已存在相同的凭证
    existing = await storage.get_by_key(
        PROVIDER_GEMINI,
        CREDENTIAL_TYPE_OAUTH_WEB_B,
        credential_key
    )

    if existing:
        # 更新现有凭证
        await storage.update_note(
            PROVIDER_GEMINI,
            CREDENTIAL_TYPE_OAUTH_WEB_B,
            credential_key,
            note_data
        )
        if account:
            await storage.update_account(
                PROVIDER_GEMINI,
                CREDENTIAL_TYPE_OAUTH_WEB_B,
                credential_key,
                account
            )
        logger.debug(f"[OAuth] 更新现有 Gemini 商业版凭证")
    else:
        # 添加新凭证
        await storage.add(record)
        logger.debug(f"[OAuth] 添加新 Gemini 商业版凭证")

    return credential_key


async def _store_gemini_web_credential(credential, credential_type: str = None) -> str:
    """
    存储 Gemini Web 凭证

    Args:
        credential: GeminiWebCredential 对象
        credential_type: 凭证类型 (oauth-web-b 或 oauth-web-c)，如果为 None 则根据 credential.version 推断

    Returns:
        凭证 ID（SECURE_1PSID）
    """
    from app.core.credential_manager import credential_manager as storage_manager
    from app.core.credential_storage import CREDENTIAL_TYPE_OAUTH_WEB_B, CREDENTIAL_TYPE_OAUTH_WEB_C
    from app.services.oauth.gemini_web import GeminiWebVersion
    import json

    storage = storage_manager.get_storage()

    # 使用 SECURE_1PSID 作为凭证 key
    credential_key = credential.secure_1psid

    # 将凭证数据存储在 note 字段中（JSON 格式）
    credential_data = json.dumps(credential.to_dict(), ensure_ascii=False)

    # 确定凭证类型
    if credential_type is None:
        # 根据 credential.version 推断
        if hasattr(credential, 'version'):
            if credential.version == GeminiWebVersion.BUSINESS:
                credential_type = CREDENTIAL_TYPE_OAUTH_WEB_B
            else:
                credential_type = CREDENTIAL_TYPE_OAUTH_WEB_C
        else:
            credential_type = CREDENTIAL_TYPE_OAUTH_WEB_C  # 默认消费者版

    # 创建凭证记录
    record = CredentialRecord(
        provider=PROVIDER_GEMINI,
        credential_type=credential_type,
        credential_key=credential_key,
        account=credential.email or "",
        status=CREDENTIAL_STATUS_ACTIVE,
        tags=[],
        note=credential_data,
        remaining_queries=-1,  # -1 表示未使用
        heavy_remaining_queries=-1,
        failed_count=0,
    )

    # 检查是否已存在相同的凭证
    existing = await storage.get_by_key(
        PROVIDER_GEMINI,
        credential_type,
        credential_key
    )

    if existing:
        # 更新现有凭证
        await storage.update_note(
            PROVIDER_GEMINI,
            credential_type,
            credential_key,
            credential_data
        )
        if credential.email:
            await storage.update_account(
                PROVIDER_GEMINI,
                credential_type,
                credential_key,
                credential.email
            )
        logger.debug(f"[OAuth] 更新现有 Gemini Web 凭证 ({credential_type})")
    else:
        # 添加新凭证
        await storage.add(record)
        logger.debug(f"[OAuth] 添加新 Gemini Web 凭证 ({credential_type})")

    logger.debug(f"[OAuth] Gemini Web 凭证存储成功 ({credential_type})")

    return credential_key


async def _mark_gemini_web_credential_invalid(credential_key: str) -> None:
    """
    标记 Gemini Web 凭证为失效

    Args:
        credential_key: 凭证 key (SECURE_1PSID)
    """
    from app.core.credential_manager import credential_manager as storage_manager
    from app.services.oauth.gemini_web import mask_cookie

    try:
        storage = storage_manager.get_storage()
        await storage.update_status(
            PROVIDER_GEMINI,
            CREDENTIAL_TYPE_OAUTH_WEB,
            credential_key,
            "失效"
        )
        logger.info(f"[OAuth] Gemini Web 凭证已标记为失效: {mask_cookie(credential_key)}")
    except Exception as e:
        logger.error(f"[OAuth] 标记 Gemini Web 凭证失效失败: {e}")


# === 配置验证 ===

def validate_oauth_config() -> bool:
    """
    验证 OAuth 配置
    
    在应用启动时调用，检查 OAuth 配置是否完整。
    
    Requirements: 6.4
    
    Returns:
        配置是否有效
    """
    config = get_oauth_config()
    
    if config is None:
        logger.warning(
            "[OAuth] OAuth 配置不完整，Gemini OAuth 功能将不可用。"
            "请设置 oauth_client_id 和 oauth_client_secret"
        )
        return False
    
    if not config.is_configured():
        logger.warning(
            "[OAuth] OAuth 配置无效，缺少必要字段。"
            f"client_id: {'已设置' if config.client_id else '未设置'}, "
            f"client_secret: {'已设置' if config.client_secret else '未设置'}, "
            f"redirect_uri: {config.redirect_uri or '未设置'}"
        )
        return False
    
    logger.info(
        f"[OAuth] OAuth 配置验证通过，redirect_uri: {config.redirect_uri}"
    )
    return True


# === Claude OAuth 辅助函数 ===

async def _store_claude_oauth_credential(token_info) -> str:
    """
    存储 Claude OAuth 凭证
    
    Args:
        token_info: ClaudeTokenInfo 对象
        
    Returns:
        凭证 ID（credential_key）
    """
    from app.core.credential_manager import credential_manager as storage_manager
    
    storage = storage_manager.get_storage()
    
    # 创建凭证记录
    record = CredentialRecord.create_oauth_web_credential(
        provider=PROVIDER_CLAUDE,
        refresh_token=token_info.refresh_token,
        email=token_info.email,
        note=f"Claude OAuth - {token_info.email or 'unknown'}",
    )
    
    # 检查是否已存在相同的凭证
    existing = await storage.get_by_key(
        PROVIDER_CLAUDE, 
        CREDENTIAL_TYPE_OAUTH_WEB, 
        token_info.refresh_token
    )
    
    if existing:
        # 更新现有凭证的账号信息
        await storage.update_account(
            PROVIDER_CLAUDE,
            CREDENTIAL_TYPE_OAUTH_WEB,
            token_info.refresh_token,
            token_info.email or ""
        )
        logger.debug(f"[OAuth] 更新现有 Claude 凭证: {mask_token(token_info.refresh_token)}")
    else:
        # 添加新凭证
        await storage.add(record)
        logger.debug(f"[OAuth] 添加新 Claude 凭证: {mask_token(token_info.refresh_token)}")
    
    # 缓存 Token（转换为 Gemini TokenInfo 格式以复用 TokenCacheService）
    from app.services.oauth.gemini import TokenInfo
    token_cache = TokenCacheService.get_instance()
    gemini_token_info = TokenInfo(
        access_token=token_info.access_token,
        refresh_token=token_info.refresh_token,
        expires_at=token_info.expires_at,
        email=token_info.email,
        token_type=token_info.token_type,
    )
    await token_cache.set_token(token_info.refresh_token, gemini_token_info)
    
    logger.debug(f"[OAuth] Claude 凭证存储成功: {mask_token(token_info.refresh_token)}")
    
    return token_info.refresh_token


async def _mark_claude_credential_invalid(credential_key: str) -> None:
    """
    标记 Claude 凭证为失效
    
    Args:
        credential_key: 凭证 key
    """
    from app.core.credential_manager import credential_manager as storage_manager
    
    try:
        storage = storage_manager.get_storage()
        await storage.update_status(
            PROVIDER_CLAUDE,
            CREDENTIAL_TYPE_OAUTH_WEB,
            credential_key,
            "失效"
        )
        logger.info(f"[OAuth] Claude 凭证已标记为失效: {mask_token(credential_key)}")
    except Exception as e:
        logger.error(f"[OAuth] 标记 Claude 凭证失效失败: {e}")


def _render_claude_callback_result(
    success: bool,
    message: str,
    error_code: Optional[str] = None,
    credential_id: Optional[str] = None,
    email: Optional[str] = None,
) -> HTMLResponse:
    """
    渲染 Claude OAuth 回调结果 HTML 页面
    
    页面会通过 postMessage 通知父窗口授权结果。
    
    Args:
        success: 是否成功
        message: 消息
        error_code: 错误码
        credential_id: 凭证 ID
        email: 用户邮箱
        
    Returns:
        HTMLResponse
    """
    # 构建结果数据
    result_data = {
        "success": success,
        "message": message,
        "provider": "claude",
    }
    if error_code:
        result_data["error_code"] = error_code
    if credential_id:
        result_data["credential_id"] = credential_id
    if email:
        result_data["email"] = email
    
    # 转换为 JSON 字符串
    import json
    result_json = json.dumps(result_data, ensure_ascii=False)
    
    # 根据结果选择样式（Claude 使用橙色主题）
    status_class = "success" if success else "error"
    status_icon = "✓" if success else "✗"
    
    html_content = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Claude OAuth 授权结果</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #d97706 0%, #b45309 100%);
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 20px;
        }}
        .container {{
            background: white;
            border-radius: 16px;
            padding: 40px;
            max-width: 400px;
            width: 100%;
            text-align: center;
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
        }}
        .icon {{
            width: 80px;
            height: 80px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            margin: 0 auto 24px;
            font-size: 40px;
        }}
        .icon.success {{
            background: linear-gradient(135deg, #d97706 0%, #f59e0b 100%);
            color: white;
        }}
        .icon.error {{
            background: linear-gradient(135deg, #eb3349 0%, #f45c43 100%);
            color: white;
        }}
        h1 {{
            font-size: 24px;
            color: #333;
            margin-bottom: 12px;
        }}
        .message {{
            color: #666;
            font-size: 16px;
            line-height: 1.5;
            margin-bottom: 24px;
        }}
        .email {{
            background: #fef3c7;
            padding: 12px 20px;
            border-radius: 8px;
            color: #92400e;
            font-size: 14px;
            margin-bottom: 24px;
        }}
        .hint {{
            color: #999;
            font-size: 14px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="icon {status_class}">{status_icon}</div>
        <h1>{'授权成功' if success else '授权失败'}</h1>
        <p class="message">{message}</p>
        {f'<div class="email">账号: {email}</div>' if email else ''}
        <p class="hint">此窗口将自动关闭...</p>
    </div>
    
    <script>
        // 通知父窗口授权结果
        const result = {result_json};
        
        // 尝试通过 postMessage 通知父窗口
        if (window.opener) {{
            window.opener.postMessage({{
                type: 'oauth_callback',
                ...result
            }}, '*');
        }}
        
        // 3 秒后自动关闭窗口
        setTimeout(() => {{
            window.close();
        }}, 3000);
    </script>
</body>
</html>
"""
    
    return HTMLResponse(content=html_content, status_code=200)


# === Gemini HAR Cookie 提取 API ===

class GeminiExtractCookiesRequest(BaseModel):
    """Gemini Cookie 提取请求"""
    content: str  # HAR/cURL/请求头/Cookie 字符串


class GeminiExtractCookiesResponse(BaseModel):
    """Gemini Cookie 提取响应"""
    success: bool
    cookies: Optional[Dict[str, str]] = None
    full_cookie_string: Optional[str] = None
    version: Optional[str] = None  # consumer 或 business
    logs: str = ""
    message: str = ""


@router.post("/gemini/extract-cookies", response_model=GeminiExtractCookiesResponse)
async def extract_gemini_cookies(
    request: GeminiExtractCookiesRequest,
    _: bool = Depends(verify_admin_session)
) -> GeminiExtractCookiesResponse:
    """
    从 HAR/cURL/请求头中提取 Gemini Cookie
    
    支持格式:
    - HAR 文件 (浏览器 F12 → Network → 右键 → Copy as HAR)
    - cURL 命令
    - 请求头文本
    - 纯 Cookie 字符串
    
    Args:
        request: 包含原始内容的请求
        
    Returns:
        提取结果，包含 Cookie 字典和完整 Cookie 字符串
    """
    from app.services.oauth.gemini_har_parser import (
        parse_and_extract_cookies,
        validate_gemini_cookies,
    )
    
    try:
        content = request.content
        if not content or not content.strip():
            return GeminiExtractCookiesResponse(
                success=False,
                logs="",
                message="内容为空"
            )
        
        # 解析并提取 Cookie
        success, data, logs = parse_and_extract_cookies(content)
        
        if not success or not data:
            return GeminiExtractCookiesResponse(
                success=False,
                logs=logs,
                message="Cookie 提取失败"
            )
        
        cookies = data.get("cookies", {})
        full_cookie_string = data.get("full_cookie_string", "")
        
        # 验证 Cookie 是否有效
        is_valid, version, validate_msg = validate_gemini_cookies(cookies)
        
        if not is_valid:
            return GeminiExtractCookiesResponse(
                success=False,
                cookies=cookies,
                full_cookie_string=full_cookie_string,
                logs=logs + f"\n\n⚠️ {validate_msg}",
                message=validate_msg
            )
        
        logger.info(f"[OAuth] Gemini Cookie 提取成功，版本: {version}，Cookie 数量: {len(cookies)}")
        
        return GeminiExtractCookiesResponse(
            success=True,
            cookies=cookies,
            full_cookie_string=full_cookie_string,
            version=version,
            logs=logs,
            message=validate_msg
        )
        
    except Exception as e:
        logger.error(f"[OAuth] Gemini Cookie 提取异常: {e}")
        return GeminiExtractCookiesResponse(
            success=False,
            logs="",
            message=f"提取失败: {str(e)}"
        )


@router.post("/gemini/auto-add-from-har", response_model=GeminiWebOAuthExchangeResponse)
async def auto_add_gemini_from_har(
    request: GeminiExtractCookiesRequest,
    account: Optional[str] = None,
    _: bool = Depends(verify_admin_session)
) -> GeminiWebOAuthExchangeResponse:
    """
    从 HAR/cURL 自动提取 Cookie 并添加 Gemini 凭证
    
    一站式操作：提取 Cookie → 验证 → 创建凭证
    
    Args:
        request: 包含原始内容的请求
        account: 可选的账号备注名
        
    Returns:
        凭证创建结果
    """
    from app.services.oauth.gemini_har_parser import (
        parse_and_extract_cookies,
        validate_gemini_cookies,
    )
    from app.services.oauth.gemini_web import (
        get_gemini_web_service_by_credential_type,
        GeminiWebOAuthException,
    )
    
    try:
        content = request.content
        if not content or not content.strip():
            raise HTTPException(
                status_code=400,
                detail={"error": "内容为空", "code": "EMPTY_CONTENT"}
            )
        
        # 1. 解析并提取 Cookie
        success, data, logs = parse_and_extract_cookies(content)
        
        if not success or not data:
            raise HTTPException(
                status_code=400,
                detail={"error": "Cookie 提取失败", "code": "EXTRACT_FAILED", "logs": logs}
            )
        
        cookies = data.get("cookies", {})
        full_cookie_string = data.get("full_cookie_string", "")
        
        # 2. 验证 Cookie 是否有效
        is_valid, version, validate_msg = validate_gemini_cookies(cookies)
        
        if not is_valid:
            raise HTTPException(
                status_code=400,
                detail={"error": validate_msg, "code": "INVALID_COOKIES", "logs": logs}
            )
        
        # 3. 根据版本确定凭证类型
        credential_type = "oauth-web-b" if version == "business" else "oauth-web-c"
        version_name = "商业版" if version == "business" else "消费者版"
        
        logger.info(f"[OAuth] 从 HAR 自动添加 Gemini 凭证，版本: {version_name}")
        
        # 4. 商业版需要特殊处理
        if version == "business":
            # 提取商业版必需字段
            secure_c_ses = cookies.get("__Secure-C_SES", "")
            host_c_oses = cookies.get("__Host-C_OSES", "")
            
            if not secure_c_ses:
                raise HTTPException(
                    status_code=400,
                    detail={"error": "商业版 Cookie 缺少 __Secure-C_SES", "code": "MISSING_C_SES"}
                )
            
            # 商业版暂不支持自动添加（需要 csesidx 和 config_id）
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "商业版凭证需要额外参数，请使用手动添加方式",
                    "code": "BUSINESS_NOT_SUPPORTED",
                    "cookies": cookies,
                    "full_cookie_string": full_cookie_string
                }
            )
        
        # 5. 消费者版：验证并创建凭证
        service = get_gemini_web_service_by_credential_type(credential_type)
        
        credential = await service.validate_and_create_credential(
            cookie_str=full_cookie_string,
            account=account,
        )
        
        # 6. 存储凭证
        credential_id = await _store_gemini_web_credential(credential, credential_type)
        
        logger.info(f"[OAuth] Gemini 凭证从 HAR 自动创建成功，account: {account or 'unknown'}")
        
        return GeminiWebOAuthExchangeResponse(
            success=True,
            credential_id=credential_id,
            email=account,
            models=credential.models,
            version=credential.version.value if hasattr(credential.version, 'value') else str(credential.version),
            message=f"凭证创建成功 ({version_name})"
        )
        
    except GeminiWebOAuthException as e:
        logger.error(f"[OAuth] Gemini HAR 凭证创建失败: {e.message}")
        raise HTTPException(
            status_code=400,
            detail={"error": e.message, "code": e.error_code}
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[OAuth] Gemini HAR 凭证创建异常: {e}")
        raise HTTPException(
            status_code=500,
            detail={"error": f"凭证创建失败: {e}", "code": "AUTO_ADD_ERROR"}
        )
