"""管理接口 - 凭证管理和系统配置"""

import json
import secrets
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from pathlib import Path
from fastapi import APIRouter, HTTPException, Depends, Header
from pydantic import BaseModel

from app.core.config import setting
from app.core.logger import logger
from app.services.token.manager_v2 import credential_manager, TokenType as GenericTokenType
from app.services.grok.token import token_manager
from app.models.grok_models import TokenType


router = APIRouter(tags=["管理"])

# 常量
DATA_DIR = Path(__file__).parents[3] / "data"
TEMP_DIR = DATA_DIR / "temp"
IMAGE_CACHE_DIR = TEMP_DIR / "image"
VIDEO_CACHE_DIR = TEMP_DIR / "video"
SESSION_FILE = DATA_DIR / "sessions.json"
SESSION_EXPIRE_HOURS = 24
BYTES_PER_KB = 1024
BYTES_PER_MB = 1024 * 1024


# === Session 持久化管理 ===

def _load_sessions() -> Dict[str, datetime]:
    """从文件加载 sessions"""
    if not SESSION_FILE.exists():
        return {}
    try:
        with open(SESSION_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        # 转换字符串为 datetime，并过滤过期的 session
        sessions = {}
        now = datetime.now()
        for token, expire_str in data.items():
            expire_time = datetime.fromisoformat(expire_str)
            if expire_time > now:
                sessions[token] = expire_time
        return sessions
    except Exception as e:
        logger.warning(f"[Admin] 加载 sessions 失败: {e}")
        return {}


def _save_sessions(sessions: Dict[str, datetime]) -> None:
    """保存 sessions 到文件"""
    try:
        # 转换 datetime 为字符串
        data = {token: expire.isoformat() for token, expire in sessions.items()}
        with open(SESSION_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"[Admin] 保存 sessions 失败: {e}")


# 会话存储 - 启动时从文件加载
_sessions: Dict[str, datetime] = _load_sessions()


# === 请求/响应模型 ===

class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    success: bool
    token: Optional[str] = None
    message: str


class AddCredentialsRequest(BaseModel):
    credentials: List[str]
    credential_type: str
    credentials: List[str]
    credential_type: str
    provider: str = "grok"  # 默认为 grok，支持 grok, openai, claude, gemini
    cache_enabled: bool = False  # 是否启用缓存（仅 Vertex AI）
    cache_ttl_seconds: Optional[int] = None  # 缓存时长（仅 Vertex AI）


class DeleteCredentialsRequest(BaseModel):
    credentials: List[str]
    credential_type: str
    provider: str = "grok"  # 默认为 grok，支持 grok, openai, claude, gemini


class CredentialInfo(BaseModel):
    credential: str
    credential_type: str
    provider: str = "grok"  # 默认为 grok
    account: str = ""  # 凭证账号
    created_time: Optional[int] = None
    remaining_queries: int
    heavy_remaining_queries: int
    status: str
    tags: List[str] = []
    note: str = ""
    cache_enabled: bool = False  # 缓存启用状态
    cache_ttl_seconds: Optional[int] = None  # 缓存时长


class CredentialListResponse(BaseModel):
    success: bool
    data: List[CredentialInfo]
    total: int


class UpdateSettingsRequest(BaseModel):
    global_config: Optional[Dict[str, Any]] = None
    grok_config: Optional[Dict[str, Any]] = None


class UpdateCredentialTagsRequest(BaseModel):
    credential: str
    credential_type: str
    tags: List[str]
    provider: str = "grok"  # 默认为 grok，支持 grok, openai, claude, gemini


class UpdateCredentialNoteRequest(BaseModel):
    credential: str
    credential_type: str
    note: str
    provider: str = "grok"


class UpdateCredentialAccountRequest(BaseModel):
    credential: str
    credential_type: str
    account: str
    provider: str = "grok"


class TestCredentialRequest(BaseModel):
    credential: str
    credential_type: str
    provider: str = "grok"  # 添加 provider 参数


class UpdateCredentialValueRequest(BaseModel):
    old_credential: str
    new_credential: str
    credential_type: str
    provider: str = "grok"


class EditCredentialRequest(BaseModel):
    """统一编辑凭证请求"""
    credential: str  # 凭证 key
    credential_type: str
    provider: str = "grok"
    # 可选更新字段
    new_credential: Optional[str] = None  # 新凭证值（如果要修改凭证本身）
    tags: Optional[List[str]] = None
    note: Optional[str] = None
    account: Optional[str] = None
    status: Optional[str] = None
    cache_enabled: Optional[bool] = None  # 缓存启用状态（仅对 Vertex AI 凭证有效）
    cache_ttl_seconds: Optional[int] = None  # 缓存时长（仅对 Vertex AI 凭证有效）


# === 辅助函数 ===

# 有效的 Provider 列表
VALID_PROVIDERS = ["grok", "openai", "claude", "gemini", "kiro", "vertex-gemini"]

# Provider 支持的凭证类型映射
PROVIDER_CREDENTIAL_TYPES = {
    "grok": ["sso", "ssoSuper"],
    "openai": ["keys"],
    "claude": ["keys", "oauth"],
    "gemini": ["keys", "oauth", "oauth-web", "oauth-web-b", "oauth-web-c", "oauth-cli"],
    "kiro": ["kiro"],
    "vertex-gemini": ["keys"],  # Vertex AI Gemini 使用 API Key
}

# 凭证类型到 GenericTokenType 的映射
CREDENTIAL_TYPE_MAP = {
    "sso": GenericTokenType.SSO_NORMAL,
    "ssoSuper": GenericTokenType.SSO_SUPER,
    "keys": GenericTokenType.KEYS,
    "oauth": GenericTokenType.OAUTH,
    "oauth-web": GenericTokenType.OAUTH_WEB,
    "oauth-web-b": GenericTokenType.OAUTH_WEB_B,
    "oauth-web-c": GenericTokenType.OAUTH_WEB_C,
    "oauth-cli": GenericTokenType.OAUTH_CLI,
    "kiro": GenericTokenType.KIRO,
}


def validate_provider(provider: str) -> str:
    """验证 Provider"""
    if provider not in VALID_PROVIDERS:
        raise HTTPException(
            status_code=400,
            detail={"error": f"无效的 Provider: {provider}", "code": "INVALID_PROVIDER"}
        )
    return provider


def validate_credential_type_for_provider(credential_type_str: str, provider: str) -> GenericTokenType:
    """验证凭证类型（支持多 Provider）"""
    valid_types = PROVIDER_CREDENTIAL_TYPES.get(provider, [])
    if credential_type_str not in valid_types:
        raise HTTPException(
            status_code=400,
            detail={
                "error": f"Provider {provider} 不支持凭证类型 {credential_type_str}，有效类型: {valid_types}",
                "code": "INVALID_TYPE"
            }
        )
    return CREDENTIAL_TYPE_MAP.get(credential_type_str, GenericTokenType.KEYS)


def validate_credential_type(credential_type_str: str) -> TokenType:
    """验证凭证类型（兼容旧接口，支持所有类型）"""
    # 支持所有凭证类型
    valid_types = ["sso", "ssoSuper", "keys", "oauth"]
    if credential_type_str not in valid_types:
        raise HTTPException(
            status_code=400,
            detail={"error": f"无效的凭证类型: {credential_type_str}，有效类型: {valid_types}", "code": "INVALID_TYPE"}
        )
    # 映射到 TokenType（keys 和 oauth 映射到 NORMAL，因为它们不区分普通/高级）
    if credential_type_str == "ssoSuper":
        return TokenType.SUPER
    return TokenType.NORMAL


def parse_created_time(created_time) -> Optional[int]:
    """解析创建时间"""
    if isinstance(created_time, str):
        return int(created_time) if created_time else None
    elif isinstance(created_time, int):
        return created_time
    return None


def calculate_credential_stats(credentials: Dict[str, Any], credential_type: str) -> Dict[str, int]:
    """计算凭证统计"""
    total = len(credentials)
    expired = sum(1 for t in credentials.values() if t.get("status") == "expired")

    if credential_type == "normal":
        unused = sum(1 for t in credentials.values()
                    if t.get("status") != "expired" and t.get("remainingQueries", -1) == -1)
        limited = sum(1 for t in credentials.values()
                     if t.get("status") != "expired" and t.get("remainingQueries", -1) == 0)
        active = sum(1 for t in credentials.values()
                    if t.get("status") != "expired" and t.get("remainingQueries", -1) > 0)
    else:
        unused = sum(1 for t in credentials.values()
                    if t.get("status") != "expired" and
                    t.get("remainingQueries", -1) == -1 and t.get("heavyremainingQueries", -1) == -1)
        limited = sum(1 for t in credentials.values()
                     if t.get("status") != "expired" and
                     (t.get("remainingQueries", -1) == 0 or t.get("heavyremainingQueries", -1) == 0))
        active = sum(1 for t in credentials.values()
                    if t.get("status") != "expired" and
                    (t.get("remainingQueries", -1) > 0 or t.get("heavyremainingQueries", -1) > 0))

    return {"total": total, "unused": unused, "limited": limited, "expired": expired, "active": active}


def verify_admin_session(authorization: Optional[str] = Header(None)) -> bool:
    """验证管理员会话"""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail={"error": "未授权访问", "code": "UNAUTHORIZED"})
    
    token = authorization[7:]
    
    if token not in _sessions:
        raise HTTPException(status_code=401, detail={"error": "会话无效", "code": "SESSION_INVALID"})
    
    if datetime.now() > _sessions[token]:
        del _sessions[token]
        _save_sessions(_sessions)  # 持久化保存
        raise HTTPException(status_code=401, detail={"error": "会话已过期", "code": "SESSION_EXPIRED"})
    
    return True


def get_credential_status(credential_data: Dict[str, Any], credential_type: str) -> str:
    """获取凭证状态"""
    if credential_data.get("status") == "expired":
        return "失效"
    if credential_data.get("status") == "disabled":
        return "已禁用"
    
    remaining = credential_data.get("remainingQueries", -1)
    heavy_remaining = credential_data.get("heavyremainingQueries", -1)
    
    relevant = max(remaining, heavy_remaining) if credential_type == "ssoSuper" else remaining
    
    if relevant == -1:
        return "未使用"
    elif relevant == 0:
        return "限流中"
    else:
        return "正常"


def _calculate_dir_size(directory: Path) -> int:
    """计算目录大小"""
    total = 0
    for file_path in directory.iterdir():
        if file_path.is_file():
            try:
                total += file_path.stat().st_size
            except Exception as e:
                logger.warning(f"[Admin] 无法获取文件大小: {file_path.name}, {e}")
    return total


def _format_size(size_bytes: int) -> str:
    """格式化文件大小"""
    size_mb = size_bytes / BYTES_PER_MB
    if size_mb < 1:
        return f"{size_bytes / BYTES_PER_KB:.1f} KB"
    return f"{size_mb:.1f} MB"


# === 页面路由 (已废弃，改用 Vue SPA) ===
# 注意：旧的 /login 和 /manage 路由已移除
# 前端页面现在统一由 main.py 中定义的 Vue SPA 路由提供
# 旧的 app/template 目录中的 HTML 文件已不再使用


# === API端点 ===

@router.post("/api/login", response_model=LoginResponse)
async def admin_login(request: LoginRequest) -> LoginResponse:
    """管理员登录"""
    try:
        logger.debug(f"[Admin] 登录尝试: {request.username}")

        expected_user = setting.global_config.get("admin_username", "")
        expected_pass = setting.global_config.get("admin_password", "")

        if request.username != expected_user or request.password != expected_pass:
            logger.warning(f"[Admin] 登录失败: {request.username}")
            return LoginResponse(success=False, message="用户名或密码错误")

        session_token = secrets.token_urlsafe(32)
        _sessions[session_token] = datetime.now() + timedelta(hours=SESSION_EXPIRE_HOURS)
        _save_sessions(_sessions)  # 持久化保存

        logger.debug(f"[Admin] 登录成功: {request.username}")
        return LoginResponse(success=True, token=session_token, message="登录成功")

    except Exception as e:
        logger.error(f"[Admin] 登录异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"登录失败: {e}", "code": "LOGIN_ERROR"})


@router.post("/api/logout")
async def admin_logout(_: bool = Depends(verify_admin_session), authorization: Optional[str] = Header(None)) -> Dict[str, Any]:
    """管理员登出"""
    try:
        if authorization and authorization.startswith("Bearer "):
            token = authorization[7:]
            if token in _sessions:
                del _sessions[token]
                _save_sessions(_sessions)  # 持久化保存
                logger.debug("[Admin] 登出成功")
                return {"success": True, "message": "登出成功"}

        logger.warning("[Admin] 登出失败: 无效会话")
        return {"success": False, "message": "无效的会话"}

    except Exception as e:
        logger.error(f"[Admin] 登出异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"登出失败: {e}", "code": "LOGOUT_ERROR"})


@router.get("/api/credentials", response_model=CredentialListResponse)
async def list_credentials(_: bool = Depends(verify_admin_session)) -> CredentialListResponse:
    """获取凭证列表（支持多 Provider）"""
    try:
        logger.debug("[Admin] 获取凭证列表")

        credential_list: List[CredentialInfo] = []
        
        # 获取所有 Provider 的凭证
        all_tokens = await credential_manager.get_all_tokens()
        
        for provider, types in all_tokens.items():
            for credential_type, credentials in types.items():
                # 映射凭证类型到前端格式
                frontend_type = credential_type
                if credential_type == "ssoNormal":
                    frontend_type = "sso"
                elif credential_type == "ssoSuper":
                    frontend_type = "ssoSuper"
                
                for credential, data in credentials.items():
                    credential_list.append(CredentialInfo(
                        credential=credential,
                        credential_type=frontend_type,
                        provider=provider,
                        account=data.get("account", ""),
                        created_time=parse_created_time(data.get("createdTime")),
                        remaining_queries=data.get("remainingQueries", -1),
                        heavy_remaining_queries=data.get("heavyremainingQueries", -1),
                        status=get_credential_status(data, frontend_type),
                        tags=data.get("tags", []),
                        note=data.get("note", ""),
                        cache_enabled=data.get("cache_enabled", False),
                        cache_ttl_seconds=data.get("cache_ttl_seconds")
                    ))

        logger.debug(f"[Admin] 凭证列表获取成功: {len(credential_list)}个")
        return CredentialListResponse(success=True, data=credential_list, total=len(credential_list))

    except Exception as e:
        logger.error(f"[Admin] 获取凭证列表异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"获取失败: {e}", "code": "LIST_ERROR"})


@router.post("/api/credentials/add")
async def add_credentials(request: AddCredentialsRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """批量添加凭证（支持多 Provider）"""
    try:
        provider = validate_provider(request.provider)
        generic_type = validate_credential_type_for_provider(request.credential_type, provider)
        
        logger.debug(f"[Admin] 添加凭证: {provider}/{request.credential_type}, {len(request.credentials)}个")

        # 仅对 Vertex AI 启用 cache_enabled
        is_vertex = provider == "vertex-gemini"
        cache_enabled = request.cache_enabled if is_vertex else False
        cache_ttl_seconds = request.cache_ttl_seconds if is_vertex else None

        count = await credential_manager.add_token(provider, generic_type, request.credentials, cache_enabled=cache_enabled, cache_ttl_seconds=cache_ttl_seconds)

        logger.debug(f"[Admin] 凭证添加成功: {count}个")
        return {"success": True, "message": f"成功添加 {count} 个凭证", "count": count}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Admin] 凭证添加异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"添加失败: {e}", "code": "ADD_ERROR"})


class AddKiroCredentialRequest(BaseModel):
    """添加 Kiro 凭证请求"""
    file_path: str
    account: Optional[str] = None


@router.post("/api/credentials/kiro/add")
async def add_kiro_credential(request: AddKiroCredentialRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """
    添加 Kiro 凭证
    
    从指定路径读取凭证文件，解析并存储到数据库。
    """
    import os
    
    try:
        # 展开 ~ 为用户目录
        file_path = os.path.expanduser(request.file_path)
        
        logger.debug(f"[Admin] 添加 Kiro 凭证，文件路径: {file_path}")
        
        # 检查文件是否存在
        if not os.path.exists(file_path):
            raise HTTPException(
                status_code=400, 
                detail={"error": f"文件不存在: {request.file_path}", "code": "FILE_NOT_FOUND"}
            )
        
        # 读取文件内容
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
        except Exception as e:
            raise HTTPException(
                status_code=400, 
                detail={"error": f"读取文件失败: {e}", "code": "FILE_READ_ERROR"}
            )
        
        # 解析 JSON
        try:
            creds_data = json.loads(content)
        except json.JSONDecodeError as e:
            raise HTTPException(
                status_code=400, 
                detail={"error": f"JSON 格式错误: {e}", "code": "JSON_PARSE_ERROR"}
            )
        
        # 验证必需字段
        if not creds_data.get("refreshToken"):
            raise HTTPException(
                status_code=400, 
                detail={"error": "缺少 refreshToken 字段", "code": "MISSING_REFRESH_TOKEN"}
            )
        
        # 提取账号信息
        account = request.account
        if not account:
            # 尝试从 profileArn 提取
            profile_arn = creds_data.get("profileArn", "")
            if profile_arn:
                # profileArn 格式: arn:aws:codewhisperer:us-east-1:123456789:profile/xxx
                account = profile_arn.split("/")[-1] if "/" in profile_arn else profile_arn
        
        # 存储凭证（整个 JSON 作为 credential_key）
        from app.core.credential_storage import CredentialRecord, CREDENTIAL_TYPE_KIRO, PROVIDER_KIRO
        
        record = CredentialRecord(
            provider=PROVIDER_KIRO,
            credential_type=CREDENTIAL_TYPE_KIRO,
            credential_key=content,  # 存储原始 JSON
            account=account or "",
            status="active",
        )
        
        storage = credential_manager._ensure_storage()
        credential_id = await storage.add(record)
        
        logger.info(f"[Admin] Kiro 凭证添加成功，ID: {credential_id}, 账号: {account}")
        
        return {
            "success": True, 
            "message": "凭证添加成功",
            "credential_id": str(credential_id),
            "account": account
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Admin] Kiro 凭证添加异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"添加失败: {e}", "code": "ADD_ERROR"})


@router.get("/api/credentials/kiro/usage")
async def get_kiro_usage(_: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """
    获取所有 Kiro 凭证的用量信息
    
    遍历所有 Kiro 凭证，调用 AWS Q API 获取用量信息。
    """
    from app.services.providers.kiro.usage import get_credential_usage
    from app.core.credential_storage import PROVIDER_KIRO, CREDENTIAL_TYPE_KIRO
    
    try:
        logger.debug("[Admin] 获取 Kiro 用量信息")
        
        # 获取所有 Kiro 凭证
        all_tokens = await credential_manager.get_all_tokens()
        kiro_tokens = all_tokens.get(PROVIDER_KIRO, {}).get(CREDENTIAL_TYPE_KIRO, {})
        
        if not kiro_tokens:
            return {
                "success": True,
                "data": {
                    "credentials": [],
                    "total_usage_limit": 0,
                    "total_current_usage": 0,
                    "total_balance": 0,
                }
            }
        
        # 获取每个凭证的用量
        usage_list = []
        total_usage_limit = 0.0
        total_current_usage = 0.0
        total_balance = 0.0
        
        for credential_key, credential_data in kiro_tokens.items():
            account = credential_data.get("account", "")
            
            # 调用用量 API
            usage_info = await get_credential_usage(credential_key)
            
            usage_item = {
                "account": account,
                "subscription_title": usage_info.subscription_title,
                "usage_limit": usage_info.usage_limit,
                "current_usage": usage_info.current_usage,
                "balance": usage_info.balance,
                "is_low_balance": usage_info.is_low_balance,
            }
            usage_list.append(usage_item)
            
            # 累计总量
            total_usage_limit += usage_info.usage_limit
            total_current_usage += usage_info.current_usage
            total_balance += usage_info.balance
        
        logger.debug(f"[Admin] Kiro 用量获取成功: {len(usage_list)} 个凭证")
        
        return {
            "success": True,
            "data": {
                "credentials": usage_list,
                "total_usage_limit": total_usage_limit,
                "total_current_usage": total_current_usage,
                "total_balance": total_balance,
            }
        }
        
    except Exception as e:
        logger.error(f"[Admin] 获取 Kiro 用量异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"获取失败: {e}", "code": "KIRO_USAGE_ERROR"})


@router.post("/api/credentials/delete")
async def delete_credentials(request: DeleteCredentialsRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """批量删除凭证（支持多 Provider）"""
    try:
        provider = validate_provider(request.provider)
        generic_type = validate_credential_type_for_provider(request.credential_type, provider)
        
        logger.debug(f"[Admin] 删除凭证: {provider}/{request.credential_type}, {len(request.credentials)}个")

        count = await credential_manager.delete_token(provider, generic_type, request.credentials)

        logger.debug(f"[Admin] 凭证删除成功: {count}个")
        return {"success": True, "message": f"成功删除 {count} 个凭证", "count": count}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Admin] 凭证删除异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"删除失败: {e}", "code": "DELETE_ERROR"})


@router.get("/api/settings")
async def get_settings(_: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """获取配置"""
    try:
        logger.debug("[Admin] 获取配置")
        return {"success": True, "data": {"global": setting.global_config, "grok": setting.grok_config}}
    except Exception as e:
        logger.error(f"[Admin] 获取配置失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"获取失败: {e}", "code": "GET_SETTINGS_ERROR"})


@router.post("/api/settings")
async def update_settings(request: UpdateSettingsRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """更新配置"""
    try:
        logger.debug("[Admin] 更新配置")
        await setting.save(global_config=request.global_config, grok_config=request.grok_config)
        logger.debug("[Admin] 配置更新成功")
        return {"success": True, "message": "配置更新成功"}
    except Exception as e:
        logger.error(f"[Admin] 更新配置失败: {e}")
        raise HTTPException(status_code=500, detail={"error": f"更新失败: {e}", "code": "UPDATE_SETTINGS_ERROR"})


@router.get("/api/cache/size")
async def get_cache_size(_: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """获取缓存大小"""
    try:
        logger.debug("[Admin] 获取缓存大小")

        image_size = _calculate_dir_size(IMAGE_CACHE_DIR) if IMAGE_CACHE_DIR.exists() else 0
        video_size = _calculate_dir_size(VIDEO_CACHE_DIR) if VIDEO_CACHE_DIR.exists() else 0
        total_size = image_size + video_size

        logger.debug(f"[Admin] 缓存大小: 图片{_format_size(image_size)}, 视频{_format_size(video_size)}")
        
        return {
            "success": True,
            "data": {
                "image_size": _format_size(image_size),
                "video_size": _format_size(video_size),
                "total_size": _format_size(total_size),
                "image_size_bytes": image_size,
                "video_size_bytes": video_size,
                "total_size_bytes": total_size
            }
        }

    except Exception as e:
        logger.error(f"[Admin] 获取缓存大小异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"获取失败: {e}", "code": "CACHE_SIZE_ERROR"})


@router.post("/api/cache/clear")
async def clear_cache(_: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """清理所有缓存"""
    try:
        logger.debug("[Admin] 清理缓存")

        image_count = 0
        video_count = 0

        # 清理图片
        if IMAGE_CACHE_DIR.exists():
            for file_path in IMAGE_CACHE_DIR.iterdir():
                if file_path.is_file():
                    try:
                        file_path.unlink()
                        image_count += 1
                    except Exception as e:
                        logger.error(f"[Admin] 删除失败: {file_path.name}, {e}")

        # 清理视频
        if VIDEO_CACHE_DIR.exists():
            for file_path in VIDEO_CACHE_DIR.iterdir():
                if file_path.is_file():
                    try:
                        file_path.unlink()
                        video_count += 1
                    except Exception as e:
                        logger.error(f"[Admin] 删除失败: {file_path.name}, {e}")

        total = image_count + video_count
        logger.debug(f"[Admin] 缓存清理完成: 图片{image_count}, 视频{video_count}")

        return {
            "success": True,
            "message": f"成功清理缓存，删除图片 {image_count} 个，视频 {video_count} 个，共 {total} 个文件",
            "data": {"deleted_count": total, "image_count": image_count, "video_count": video_count}
        }

    except Exception as e:
        logger.error(f"[Admin] 清理缓存异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"清理失败: {e}", "code": "CACHE_CLEAR_ERROR"})


@router.post("/api/cache/clear/images")
async def clear_image_cache(_: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """清理图片缓存"""
    try:
        logger.debug("[Admin] 清理图片缓存")

        count = 0
        if IMAGE_CACHE_DIR.exists():
            for file_path in IMAGE_CACHE_DIR.iterdir():
                if file_path.is_file():
                    try:
                        file_path.unlink()
                        count += 1
                    except Exception as e:
                        logger.error(f"[Admin] 删除失败: {file_path.name}, {e}")

        logger.debug(f"[Admin] 图片缓存清理完成: {count}个")
        return {"success": True, "message": f"成功清理图片缓存，删除 {count} 个文件", "data": {"deleted_count": count, "type": "images"}}

    except Exception as e:
        logger.error(f"[Admin] 清理图片缓存异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"清理失败: {e}", "code": "IMAGE_CACHE_CLEAR_ERROR"})


@router.post("/api/cache/clear/videos")
async def clear_video_cache(_: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """清理视频缓存"""
    try:
        logger.debug("[Admin] 清理视频缓存")

        count = 0
        if VIDEO_CACHE_DIR.exists():
            for file_path in VIDEO_CACHE_DIR.iterdir():
                if file_path.is_file():
                    try:
                        file_path.unlink()
                        count += 1
                    except Exception as e:
                        logger.error(f"[Admin] 删除失败: {file_path.name}, {e}")

        logger.debug(f"[Admin] 视频缓存清理完成: {count}个")
        return {"success": True, "message": f"成功清理视频缓存，删除 {count} 个文件", "data": {"deleted_count": count, "type": "videos"}}

    except Exception as e:
        logger.error(f"[Admin] 清理视频缓存异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"清理失败: {e}", "code": "VIDEO_CACHE_CLEAR_ERROR"})


@router.get("/api/stats")
async def get_stats(_: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """获取统计信息（使用统一凭证管理器）"""
    try:
        logger.debug("[Admin] 开始获取统计信息")

        # 使用统一的 credential_manager 获取所有凭证
        all_tokens = await credential_manager.get_all_tokens()
        
        # 初始化统计
        normal_stats = {"total": 0, "active": 0, "unused": 0, "limited": 0, "expired": 0}
        super_stats = {"total": 0, "active": 0, "unused": 0, "limited": 0, "expired": 0}
        
        # 按 Provider 分组统计
        provider_stats: Dict[str, Dict[str, Any]] = {}
        provider_display_names = {
            "grok": "xAI",
            "openai": "OpenAI",
            "claude": "Anthropic",
            "gemini": "Google AI",
            "kiro": "Kiro",
            "vertex-gemini": "Vertex AI"
        }
        
        # 遍历所有 Provider 的凭证
        for provider, types in all_tokens.items():
            if provider not in provider_stats:
                provider_stats[provider] = {
                    "provider": provider,
                    "provider_display": provider_display_names.get(provider, provider),
                    "stats": {"total": 0, "active": 0, "unused": 0, "limited": 0, "expired": 0}
                }
            
            for credential_type, credentials in types.items():
                for credential, data in credentials.items():
                    # Provider 统计
                    p_stats = provider_stats[provider]["stats"]
                    p_stats["total"] += 1
                    
                    status = data.get("status")
                    remaining = data.get("remainingQueries", -1)
                    heavy_remaining = data.get("heavyremainingQueries", -1)
                    
                    if status == "expired":
                        p_stats["expired"] += 1
                    elif remaining == -1 and heavy_remaining == -1:
                        p_stats["unused"] += 1
                    elif remaining == 0 or heavy_remaining == 0:
                        p_stats["limited"] += 1
                    else:
                        p_stats["active"] += 1
                    
                    # 普通/Super 统计（仅 Grok SSO 凭证）
                    if credential_type == "ssoNormal":
                        normal_stats["total"] += 1
                        if status == "expired":
                            normal_stats["expired"] += 1
                        elif remaining == -1:
                            normal_stats["unused"] += 1
                        elif remaining == 0:
                            normal_stats["limited"] += 1
                        else:
                            normal_stats["active"] += 1
                    elif credential_type == "ssoSuper":
                        super_stats["total"] += 1
                        if status == "expired":
                            super_stats["expired"] += 1
                        elif remaining == -1 and heavy_remaining == -1:
                            super_stats["unused"] += 1
                        elif remaining == 0 or heavy_remaining == 0:
                            super_stats["limited"] += 1
                        else:
                            super_stats["active"] += 1
        
        total = sum(p["stats"]["total"] for p in provider_stats.values())
        by_provider = list(provider_stats.values())

        logger.debug(f"[Admin] 统计信息获取成功 - 普通凭证: {normal_stats['total']}, Super 凭证: {super_stats['total']}, 总计: {total}")
        return {"success": True, "data": {"normal": normal_stats, "super": super_stats, "total": total, "by_provider": by_provider}}

    except Exception as e:
        logger.error(f"[Admin] 获取统计信息异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"获取失败: {e}", "code": "STATS_ERROR"})


@router.get("/api/storage/mode")
async def get_storage_mode() -> Dict[str, Any]:
    """获取存储模式"""
    try:
        logger.debug("[Admin] 获取存储模式")
        import os
        mode = os.getenv("STORAGE_MODE", "file").upper()
        return {"success": True, "data": {"mode": mode}}
    except Exception as e:
        logger.error(f"[Admin] 获取存储模式异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"获取失败: {e}", "code": "STORAGE_MODE_ERROR"})


@router.post("/api/credentials/tags")
async def update_credential_tags(request: UpdateCredentialTagsRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """更新凭证标签（支持多 Provider）"""
    try:
        logger.debug(f"[Admin] 更新凭证标签: {request.provider}/{request.credential_type}/{request.credential[:10]}..., {request.tags}")

        # 使用新的 credential_manager
        from app.core.credential_manager import credential_manager as storage_manager
        storage = storage_manager.get_storage()
        
        success = await storage.update_tags(
            provider=request.provider,
            credential_type=request.credential_type,
            credential_key=request.credential,
            tags=request.tags
        )

        if not success:
            raise HTTPException(status_code=404, detail={"error": "凭证不存在", "code": "CREDENTIAL_NOT_FOUND"})

        logger.debug(f"[Admin] 凭证标签更新成功: {request.credential[:10]}...")
        return {"success": True, "message": "标签更新成功", "tags": request.tags}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Admin] 凭证标签更新异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"更新失败: {e}", "code": "UPDATE_TAGS_ERROR"})


@router.get("/api/credentials/tags/all")
async def get_all_tags(_: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """获取所有标签"""
    try:
        logger.debug("[Admin] 获取所有标签")

        all_credentials = token_manager.get_tokens()
        tags_set = set()

        for credential_type_data in all_credentials.values():
            for credential_data in credential_type_data.values():
                tags = credential_data.get("tags", [])
                if isinstance(tags, list):
                    tags_set.update(tags)

        tags_list = sorted(list(tags_set))
        logger.debug(f"[Admin] 标签获取成功: {len(tags_list)}个")
        return {"success": True, "data": tags_list}

    except Exception as e:
        logger.error(f"[Admin] 获取标签异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"获取失败: {e}", "code": "GET_TAGS_ERROR"})


@router.post("/api/credentials/note")
async def update_credential_note(request: UpdateCredentialNoteRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """更新凭证备注（支持多 Provider）"""
    try:
        logger.debug(f"[Admin] 更新凭证备注: {request.provider}/{request.credential_type}/{request.credential[:10]}...")

        # 使用新的 credential_manager
        from app.core.credential_manager import credential_manager as storage_manager
        storage = storage_manager.get_storage()
        
        success = await storage.update_note(
            provider=request.provider,
            credential_type=request.credential_type,
            credential_key=request.credential,
            note=request.note
        )

        if not success:
            raise HTTPException(status_code=404, detail={"error": "凭证不存在", "code": "CREDENTIAL_NOT_FOUND"})

        logger.debug(f"[Admin] 凭证备注更新成功: {request.credential[:10]}...")
        return {"success": True, "message": "备注更新成功", "note": request.note}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Admin] 凭证备注更新异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"更新失败: {e}", "code": "UPDATE_NOTE_ERROR"})


@router.post("/api/credentials/account")
async def update_credential_account(request: UpdateCredentialAccountRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """更新凭证账号（支持多 Provider）"""
    try:
        logger.debug(f"[Admin] 更新凭证账号: {request.provider}/{request.credential_type}/{request.credential[:10]}...")

        # 使用新的 credential_manager
        from app.core.credential_manager import credential_manager as storage_manager
        storage = storage_manager.get_storage()
        
        success = await storage.update_account(
            provider=request.provider,
            credential_type=request.credential_type,
            credential_key=request.credential,
            account=request.account
        )

        if not success:
            raise HTTPException(status_code=404, detail={"error": "凭证不存在", "code": "CREDENTIAL_NOT_FOUND"})

        logger.debug(f"[Admin] 凭证账号更新成功: {request.credential[:10]}...")
        return {"success": True, "message": "账号更新成功", "account": request.account}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Admin] 凭证账号更新异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"更新失败: {e}", "code": "UPDATE_ACCOUNT_ERROR"})


@router.post("/api/credentials/edit")
async def edit_credential(request: EditCredentialRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """统一编辑凭证（支持多 Provider）- 一次性更新凭证的多个字段"""
    try:
        logger.debug(f"[Admin] 编辑凭证: {request.provider}/{request.credential_type}/{request.credential[:10]}...")

        from app.core.credential_manager import credential_manager as storage_manager
        storage = storage_manager.get_storage()
        
        updated_fields = []
        
        # 更新凭证值（如果提供了新值）
        if request.new_credential and request.new_credential != request.credential:
            success = await storage.update_key(
                provider=request.provider,
                credential_type=request.credential_type,
                old_key=request.credential,
                new_key=request.new_credential
            )
            if not success:
                raise HTTPException(status_code=404, detail={"error": "凭证不存在", "code": "CREDENTIAL_NOT_FOUND"})
            updated_fields.append("credential")
            # 后续更新使用新的凭证 key
            credential_key = request.new_credential
        else:
            credential_key = request.credential
        
        # 更新标签（如果提供）
        if request.tags is not None:
            success = await storage.update_tags(
                provider=request.provider,
                credential_type=request.credential_type,
                credential_key=credential_key,
                tags=request.tags
            )
            if success:
                updated_fields.append("tags")
        
        # 更新备注（如果提供）
        if request.note is not None:
            success = await storage.update_note(
                provider=request.provider,
                credential_type=request.credential_type,
                credential_key=credential_key,
                note=request.note
            )
            if success:
                updated_fields.append("note")
        
        # 更新账号（如果提供）
        if request.account is not None:
            success = await storage.update_account(
                provider=request.provider,
                credential_type=request.credential_type,
                credential_key=credential_key,
                account=request.account
            )
            if success:
                updated_fields.append("account")

        # 更新状态（如果提供，例如禁用/启用）
        if request.status is not None:
            success = await storage.update_status(
                provider=request.provider,
                credential_type=request.credential_type,
                credential_key=credential_key,
                status=request.status
            )
            if success:
                updated_fields.append("status")
                # 如果是开启凭证（设为 active），则重置失败计数
                if request.status == "active":
                    await storage.reset_failure(
                        provider=request.provider,
                        credential_type=request.credential_type,
                        credential_key=credential_key
                    )

        # 更新缓存启用状态（如果提供，仅对 Vertex AI 凭证有效）
        if request.cache_enabled is not None or request.cache_ttl_seconds is not None:
            if request.provider == "vertex-gemini":
                # 获取当前的 cache_enabled 状态（如果未提供）
                current_record = await storage.get_by_key(request.provider, request.credential_type, credential_key)
                current_enabled = current_record.cache_enabled if current_record else False
                
                target_enabled = request.cache_enabled if request.cache_enabled is not None else current_enabled
                
                success = await storage.update_cache_enabled(
                    provider=request.provider,
                    credential_type=request.credential_type,
                    credential_key=credential_key,
                    cache_enabled=target_enabled,
                    cache_ttl_seconds=request.cache_ttl_seconds
                )
                if success:
                    updated_fields.append("cache_enabled")
                    if request.cache_ttl_seconds is not None:
                        updated_fields.append("cache_ttl_seconds")
            else:
                logger.warning(f"[Admin] cache_enabled/cache_ttl_seconds 仅对 vertex-gemini 凭证有效，忽略此参数")
        
        if not updated_fields:
            return {"success": True, "message": "没有需要更新的字段", "updated_fields": []}
        
        logger.debug(f"[Admin] 凭证编辑成功: {credential_key[:10]}..., 更新字段: {updated_fields}")
        return {
            "success": True, 
            "message": f"凭证更新成功，已更新: {', '.join(updated_fields)}", 
            "updated_fields": updated_fields,
            "credential": credential_key
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Admin] 凭证编辑异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"更新失败: {e}", "code": "EDIT_CREDENTIAL_ERROR"})


@router.post("/api/credentials/update")
async def update_credential_value(request: UpdateCredentialValueRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """更新凭证值（支持多 Provider）"""
    try:
        logger.debug(f"[Admin] 更新凭证值: {request.provider}/{request.credential_type}/{request.old_credential[:10]}... -> {request.new_credential[:10]}...")

        # 使用新的 credential_manager
        from app.core.credential_manager import credential_manager as storage_manager
        storage = storage_manager.get_storage()
        
        success = await storage.update_key(
            provider=request.provider,
            credential_type=request.credential_type,
            old_key=request.old_credential,
            new_key=request.new_credential
        )

        if not success:
            raise HTTPException(status_code=404, detail={"error": "凭证不存在", "code": "CREDENTIAL_NOT_FOUND"})

        logger.debug(f"[Admin] 凭证值更新成功")
        return {"success": True, "message": "凭证更新成功", "new_credential": request.new_credential}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Admin] 凭证值更新异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"更新失败: {e}", "code": "UPDATE_CREDENTIAL_ERROR"})


@router.post("/api/credentials/test")
async def test_credential(request: TestCredentialRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """
    测试凭证可用性（支持多 Provider）
    
    使用 Provider 设计模式，将测试委托给对应的 Provider 实现。
    每个 Provider 实现自己的 test_credential 方法，处理特定的凭证类型。
    测试成功后会更新凭证状态。
    """
    try:
        logger.debug(f"[Admin] 测试凭证: {request.provider}/{request.credential_type}/{request.credential[:10]}...")

        # 使用 Provider Registry 获取对应的 Provider
        provider = provider_registry.get_provider(request.provider)
        
        if provider is None:
            # Provider 未注册，使用旧的 fallback 逻辑
            result = await _test_credential_fallback(request)
        else:
            # 委托给 Provider 的 test_credential 方法
            result = await provider.test_credential(request.credential, request.credential_type)
        
        # 测试成功后更新凭证状态
        if result.get("success") and result.get("data", {}).get("valid"):
            await _update_credential_status_after_test(
                request.provider, 
                request.credential_type, 
                request.credential,
                result.get("data", {})
            )
        
        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Admin] 凭证测试异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"测试失败: {e}", "code": "TEST_CREDENTIAL_ERROR"})


async def _update_credential_status_after_test(
    provider: str, 
    credential_type: str, 
    credential: str,
    test_data: Dict[str, Any]
) -> None:
    """
    测试成功后更新凭证状态
    
    根据测试结果更新凭证的 remainingQueries 等字段，
    使列表显示正确的状态。
    """
    try:
        from app.core.credential_manager import credential_manager as storage_manager
        storage = storage_manager.get_storage()
        
        # 根据 provider 和 credential_type 决定更新哪些字段
        if provider == "gemini" and credential_type in ("oauth", "oauth-web"):
            # Gemini OAuth/OAuth-Web: 测试成功表示凭证有效，设置 remainingQueries > 0
            # 由于 Gemini 不提供具体配额，我们用 1 表示"有效"
            await storage.update_remaining_queries(
                provider=provider,
                credential_type=credential_type,
                credential_key=credential,
                remaining_queries=1  # 表示凭证有效
            )
            logger.debug(f"[Admin] 已更新 Gemini {credential_type} 凭证状态: {credential[:10]}...")
        elif provider == "grok":
            # Grok: 使用测试返回的实际剩余次数
            remaining = test_data.get("remaining_queries", 1)
            await storage.update_remaining_queries(
                provider=provider,
                credential_type=credential_type,
                credential_key=credential,
                remaining_queries=remaining
            )
            logger.debug(f"[Admin] 已更新 Grok 凭证状态: {credential[:10]}..., 剩余: {remaining}")
    except Exception as e:
        # 状态更新失败不影响测试结果
        logger.warning(f"[Admin] 更新凭证状态失败: {e}")


async def _test_credential_fallback(request: TestCredentialRequest) -> Dict[str, Any]:
    """
    凭证测试的 fallback 逻辑
    
    当 Provider 未在 Registry 中注册时使用此方法。
    保持向后兼容性。
    """
    if request.provider == "gemini" and request.credential_type == "oauth":
        # Gemini OAuth 凭证测试：尝试刷新 token
        return await _test_gemini_oauth_credential(request.credential)
    elif request.provider == "gemini" and request.credential_type in ["oauth-web", "oauth-web-b", "oauth-web-c"]:
        # Gemini OAuth-Web 凭证测试：尝试刷新 SNlM0e
        return await _test_gemini_oauth_web_credential(request.credential, request.credential_type)
    elif request.provider == "grok":
        # Grok SSO 凭证测试
        return await _test_grok_credential(request.credential, request.credential_type)
    else:
        # 其他 Provider 的 API Key 测试（暂不支持）
        return {
            "success": False, 
            "message": f"暂不支持测试 {request.provider} 的 {request.credential_type} 凭证",
            "data": {"valid": False, "error_type": "unsupported"}
        }


async def _test_grok_credential(credential: str, credential_type: str) -> Dict[str, Any]:
    """测试 Grok SSO 凭证"""
    credential_type_enum = validate_credential_type(credential_type)
    auth_token = f"sso-rw={credential};sso={credential}"

    result = await token_manager.check_limits(auth_token, "grok-4-fast")

    if result:
        logger.debug(f"[Admin] Grok 凭证测试成功: {credential[:10]}...")
        return {
            "success": True,
            "message": "凭证有效",
            "data": {
                "valid": True,
                "remaining_queries": result.get("remainingTokens", -1),
                "limit": result.get("limit", -1)
            }
        }
    else:
        logger.warning(f"[Admin] Grok 凭证测试失败: {credential[:10]}...")

        all_credentials = token_manager.get_tokens()
        credential_data = all_credentials.get(credential_type_enum.value, {}).get(credential)

        if credential_data:
            if credential_data.get("status") == "expired":
                return {"success": False, "message": "凭证已失效", "data": {"valid": False, "error_type": "expired", "error_code": 401}}
            elif credential_data.get("remainingQueries") == 0:
                return {"success": False, "message": "凭证已被限流", "data": {"valid": False, "error_type": "limited", "error_code": "other"}}
            else:
                return {"success": False, "message": "服务器被block或网络错误", "data": {"valid": False, "error_type": "blocked", "error_code": 403}}
        else:
            return {"success": False, "message": "凭证数据异常", "data": {"valid": False, "error_type": "unknown", "error_code": "data_error"}}


async def _test_gemini_oauth_credential(refresh_token: str) -> Dict[str, Any]:
    """
    测试 Gemini OAuth 凭证
    
    通过尝试刷新 token 来验证 refresh_token 是否有效
    """
    from app.services.oauth.gemini import GeminiOAuthService, OAuthConfig, OAuthException, mask_token
    
    service = GeminiOAuthService(OAuthConfig.get_default())
    
    try:
        # 尝试刷新 token
        token_info = await service.refresh_token(refresh_token)
        
        logger.debug(f"[Admin] Gemini OAuth 凭证测试成功: {mask_token(refresh_token)}")
        
        return {
            "success": True,
            "message": "凭证有效",
            "data": {
                "valid": True,
                "expires_at": token_info.expires_at,
                "email": token_info.email,
                "token_status": token_info.get_token_status()
            }
        }
    except OAuthException as e:
        logger.warning(f"[Admin] Gemini OAuth 凭证测试失败: {e.message}")
        
        is_permanent = e.details.get("is_permanent", False)
        
        return {
            "success": False,
            "message": f"凭证无效: {e.message}",
            "data": {
                "valid": False,
                "error_type": "expired" if is_permanent else "temporary",
                "error_code": e.error_code
            }
        }
    except Exception as e:
        logger.error(f"[Admin] Gemini OAuth 凭证测试异常: {e}")
        return {
            "success": False,
            "message": f"测试失败: {str(e)}",
            "data": {
                "valid": False,
                "error_type": "unknown",
                "error_code": "TEST_ERROR"
            }
        }


async def _test_gemini_oauth_web_credential(credential_key: str, credential_type: str = "oauth-web") -> Dict[str, Any]:
    """
    测试 Gemini OAuth-Web 凭证 (Cookie 方式)

    通过尝试刷新 SNlM0e token 来验证凭证是否有效
    
    Args:
        credential_key: 凭证 key (SECURE_1PSID)
        credential_type: 凭证类型 (oauth-web, oauth-web-b, oauth-web-c)
    """
    from app.services.oauth.gemini_web import (
        get_gemini_web_service_by_credential_type,
        GeminiWebCredential,
        GeminiWebOAuthException,
        mask_cookie,
    )
    from app.core.credential_manager import credential_manager as storage_manager
    from app.core.credential_storage import (
        PROVIDER_GEMINI, 
        CREDENTIAL_TYPE_OAUTH_WEB,
        CREDENTIAL_TYPE_OAUTH_WEB_B,
        CREDENTIAL_TYPE_OAUTH_WEB_C,
    )
    import json

    try:
        # 从存储获取完整凭证数据
        storage = storage_manager.get_storage()
        
        # 尝试从指定的凭证类型获取
        record = await storage.get_by_key(
            PROVIDER_GEMINI,
            credential_type,
            credential_key
        )
        
        # 如果没找到，尝试从旧的 oauth-web 类型获取（向后兼容）
        if not record and credential_type in [CREDENTIAL_TYPE_OAUTH_WEB_B, CREDENTIAL_TYPE_OAUTH_WEB_C]:
            record = await storage.get_by_key(
                PROVIDER_GEMINI,
                CREDENTIAL_TYPE_OAUTH_WEB,
                credential_key
            )

        if not record:
            return {
                "success": False,
                "message": "凭证不存在",
                "data": {"valid": False, "error_type": "not_found", "error_code": "CREDENTIAL_NOT_FOUND"}
            }

        # 解析凭证数据
        try:
            credential_data = json.loads(record.note) if record.note and record.note.startswith("{") else {}
        except json.JSONDecodeError:
            credential_data = {}

        if not credential_data.get("FULL_COOKIE"):
            return {
                "success": False,
                "message": "凭证数据不完整",
                "data": {"valid": False, "error_type": "incomplete", "error_code": "INCOMPLETE_CREDENTIAL"}
            }

        # 创建凭证对象
        credential = GeminiWebCredential.from_dict(credential_data)

        # 根据凭证类型获取对应的服务
        service = get_gemini_web_service_by_credential_type(credential_type)
        updated_credential = await service.refresh_tokens(credential)

        version_name = "商业版" if credential_type == CREDENTIAL_TYPE_OAUTH_WEB_B else "消费者版"
        logger.debug(f"[Admin] Gemini OAuth-Web 凭证测试成功 ({version_name}): {mask_cookie(credential_key)}")

        # 更新存储的凭证数据
        await storage.update_note(
            PROVIDER_GEMINI,
            credential_type,
            credential_key,
            json.dumps(updated_credential.to_dict(), ensure_ascii=False)
        )

        return {
            "success": True,
            "message": "凭证有效",
            "data": {
                "valid": True,
                "snlm0e_updated": bool(updated_credential.snlm0e),
                "models": updated_credential.models,
                "version": updated_credential.version.value if hasattr(updated_credential.version, 'value') else str(updated_credential.version),
            }
        }

    except GeminiWebOAuthException as e:
        logger.warning(f"[Admin] Gemini OAuth-Web 凭证测试失败: {e.message}")
        return {
            "success": False,
            "message": f"凭证无效: {e.message}",
            "data": {
                "valid": False,
                "error_type": "expired",
                "error_code": e.error_code
            }
        }
    except Exception as e:
        logger.error(f"[Admin] Gemini OAuth-Web 凭证测试异常: {e}")
        return {
            "success": False,
            "message": f"测试失败: {str(e)}",
            "data": {
                "valid": False,
                "error_type": "unknown",
                "error_code": "TEST_ERROR"
            }
        }


# === Provider 管理 API ===
# Requirements: 9.1, 9.5

from app.services.providers.registry import provider_registry


class UpdateProviderConfigRequest(BaseModel):
    """更新 Provider 配置请求"""
    config: Dict[str, Any]


class ToggleProviderRequest(BaseModel):
    """启用/禁用 Provider 请求"""
    enabled: bool


@router.get("/api/providers")
async def list_providers(_: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """
    列出所有 Provider
    
    返回所有已注册的 Provider 及其状态信息。
    
    Requirements: 9.1
    """
    try:
        logger.debug("[Admin] 获取 Provider 列表")
        
        providers = provider_registry.list_providers()
        provider_list = []
        
        for provider in providers:
            provider_info = {
                "name": provider.name,
                "display_name": provider.display_name,
                "enabled": provider.is_enabled(),
                "models_count": len(provider.supported_models),
                "models": [
                    {
                        "id": model.id,
                        "name": model.name,
                        "capabilities": [c.value for c in model.capabilities],
                        "max_tokens": model.max_tokens,
                        "is_default": model.is_default,
                    }
                    for model in provider.supported_models
                ],
            }
            provider_list.append(provider_info)
        
        # 如果没有注册的 Provider，返回配置中的 Provider 信息
        if not provider_list:
            # 从配置获取 Provider 信息
            for provider_name in ["grok", "openai", "claude", "gemini"]:
                config = setting.get_provider_config(provider_name)
                provider_info = {
                    "name": provider_name,
                    "display_name": provider_name.capitalize(),
                    "enabled": config.get("enabled", False),
                    "models_count": 0,
                    "models": [],
                    "config_only": True,  # 标记为仅配置，未实例化
                }
                provider_list.append(provider_info)
        
        logger.debug(f"[Admin] Provider 列表获取成功: {len(provider_list)} 个")
        return {"success": True, "data": provider_list}
        
    except Exception as e:
        logger.error(f"[Admin] 获取 Provider 列表异常: {e}")
        raise HTTPException(
            status_code=500, 
            detail={"error": f"获取失败: {e}", "code": "PROVIDER_LIST_ERROR"}
        )


@router.get("/api/providers/{name}/config")
async def get_provider_config(name: str, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """
    获取 Provider 配置 schema 和当前配置
    
    返回 Provider 的配置 JSON Schema（用于前端动态渲染表单）和当前配置值。
    
    Requirements: 9.1
    """
    try:
        logger.debug(f"[Admin] 获取 Provider 配置: {name}")
        
        # 尝试从 Registry 获取 Provider
        provider = provider_registry.get_provider(name)
        
        if provider:
            # 从 Provider 实例获取 schema
            config_schema = provider.config_schema
            current_config = setting.get_provider_config(name)
            
            return {
                "success": True,
                "data": {
                    "name": provider.name,
                    "display_name": provider.display_name,
                    "enabled": provider.is_enabled(),
                    "config_schema": config_schema,
                    "current_config": current_config,
                }
            }
        else:
            # Provider 未注册，返回默认 schema
            default_schemas = {
                "grok": {
                    "type": "object",
                    "properties": {
                        "enabled": {"type": "boolean", "title": "启用", "default": True},
                        "cf_clearance": {"type": "string", "title": "CF Clearance"},
                        "x_statsig_id": {"type": "string", "title": "X Statsig ID"},
                        "dynamic_statsig": {"type": "boolean", "title": "动态 Statsig", "default": True},
                        "proxy_url": {"type": "string", "title": "服务代理"},
                        "proxy_pool_url": {"type": "string", "title": "代理池 URL"},
                        "proxy_pool_interval": {"type": "integer", "title": "代理池刷新间隔(秒)", "default": 300},
                        "filtered_tags": {"type": "string", "title": "过滤标签"},
                        "show_thinking": {"type": "boolean", "title": "显示思考", "default": True},
                        "temporary": {"type": "boolean", "title": "临时会话", "default": False},
                        "timeout": {"type": "integer", "title": "超时(秒)", "default": 120},
                    }
                },
                "openai": {
                    "type": "object",
                    "properties": {
                        "enabled": {"type": "boolean", "title": "启用", "default": False},
                        "api_key": {"type": "string", "title": "API Key", "format": "password"},
                        "base_url": {"type": "string", "title": "Base URL", "default": "https://api.openai.com/v1"},
                        "organization_id": {"type": "string", "title": "Organization ID"},
                        "proxy_url": {"type": "string", "title": "代理"},
                        "timeout": {"type": "integer", "title": "超时(秒)", "default": 120},
                        "max_retries": {"type": "integer", "title": "最大重试", "default": 3},
                    },
                    "required": ["api_key"]
                },
                "claude": {
                    "type": "object",
                    "properties": {
                        "enabled": {"type": "boolean", "title": "启用", "default": False},
                        "api_key": {"type": "string", "title": "API Key", "format": "password"},
                        "base_url": {"type": "string", "title": "Base URL", "default": "https://api.anthropic.com"},
                        "max_tokens": {"type": "integer", "title": "默认 Max Tokens", "default": 4096},
                        "proxy_url": {"type": "string", "title": "代理"},
                        "timeout": {"type": "integer", "title": "超时(秒)", "default": 120},
                    },
                    "required": ["api_key"]
                },
                "gemini": {
                    "type": "object",
                    "properties": {
                        "enabled": {"type": "boolean", "title": "启用", "default": False},
                        "api_key": {"type": "string", "title": "API Key", "format": "password"},
                        "base_url": {"type": "string", "title": "Base URL", "default": "https://generativelanguage.googleapis.com/v1beta"},
                        "project_id": {"type": "string", "title": "Project ID"},
                        "location": {"type": "string", "title": "Location", "default": "us-central1"},
                        "proxy_url": {"type": "string", "title": "代理"},
                        "timeout": {"type": "integer", "title": "超时(秒)", "default": 120},
                    },
                    "required": ["api_key"]
                },
            }
            
            if name not in default_schemas:
                raise HTTPException(
                    status_code=404,
                    detail={"error": f"Provider '{name}' not found", "code": "PROVIDER_NOT_FOUND"}
                )
            
            current_config = setting.get_provider_config(name)

            return {
                "success": True,
                "data": {
                    "name": name,
                    "display_name": name.capitalize(),
                    "enabled": current_config.get("enabled", False),
                    "config_schema": default_schemas[name],
                    "current_config": current_config,
                }
            }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Admin] 获取 Provider 配置异常: {e}")
        raise HTTPException(
            status_code=500, 
            detail={"error": f"获取失败: {e}", "code": "PROVIDER_CONFIG_ERROR"}
        )


@router.put("/api/providers/{name}/config")
async def update_provider_config(
    name: str, 
    request: UpdateProviderConfigRequest, 
    _: bool = Depends(verify_admin_session)
) -> Dict[str, Any]:
    """
    更新 Provider 配置
    
    更新指定 Provider 的配置并保存到配置文件。
    
    Requirements: 9.5
    """
    try:
        logger.debug(f"[Admin] 更新 Provider 配置: {name}")
        
        # 验证 Provider 名称
        valid_providers = ["grok", "openai", "claude", "gemini"]
        if name not in valid_providers:
            raise HTTPException(
                status_code=404,
                detail={"error": f"Provider '{name}' not found", "code": "PROVIDER_NOT_FOUND"}
            )
        
        # 获取当前配置
        current_config = setting.get_provider_config(name)
        
        # 合并新配置（保留未提供的字段）
        new_config = current_config.copy()
        for key, value in request.config.items():
            # 如果 api_key 是 "***" 开头，保留原值
            if key == "api_key" and isinstance(value, str) and value.startswith("***"):
                continue
            new_config[key] = value
        
        # 保存配置
        await setting.save_provider_config(name, new_config)
        
        # 如果 Provider 已注册，更新其状态
        provider = provider_registry.get_provider(name)
        if provider:
            if new_config.get("enabled", False):
                provider.enable()
            else:
                provider.disable()
        
        logger.debug(f"[Admin] Provider 配置更新成功: {name}")
        return {"success": True, "message": f"Provider '{name}' 配置更新成功"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Admin] 更新 Provider 配置异常: {e}")
        raise HTTPException(
            status_code=500, 
            detail={"error": f"更新失败: {e}", "code": "PROVIDER_CONFIG_UPDATE_ERROR"}
        )


@router.post("/api/providers/{name}/toggle")
async def toggle_provider(
    name: str, 
    request: ToggleProviderRequest, 
    _: bool = Depends(verify_admin_session)
) -> Dict[str, Any]:
    """
    启用/禁用 Provider
    
    快速切换 Provider 的启用状态。
    
    Requirements: 9.5
    """
    try:
        logger.debug(f"[Admin] 切换 Provider 状态: {name} -> {request.enabled}")
        
        # 验证 Provider 名称
        valid_providers = ["grok", "openai", "claude", "gemini"]
        if name not in valid_providers:
            raise HTTPException(
                status_code=404,
                detail={"error": f"Provider '{name}' not found", "code": "PROVIDER_NOT_FOUND"}
            )
        
        # 获取当前配置并更新 enabled 字段
        current_config = setting.get_provider_config(name)
        current_config["enabled"] = request.enabled
        
        # 保存配置
        await setting.save_provider_config(name, current_config)
        
        # 如果 Provider 已注册，更新其状态
        provider = provider_registry.get_provider(name)
        if provider:
            if request.enabled:
                provider.enable()
            else:
                provider.disable()
        
        status = "启用" if request.enabled else "禁用"
        logger.debug(f"[Admin] Provider 状态切换成功: {name} -> {status}")
        return {"success": True, "message": f"Provider '{name}' 已{status}"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[Admin] 切换 Provider 状态异常: {e}")
        raise HTTPException(
            status_code=500, 
            detail={"error": f"切换失败: {e}", "code": "PROVIDER_TOGGLE_ERROR"}
        )


# === 向后兼容的 Token API 路由别名 ===
# 这些路由将旧的 /api/tokens/* 端点映射到新的 /api/credentials/* 端点

@router.get("/api/tokens", response_model=CredentialListResponse, deprecated=True)
async def list_tokens_compat(_: bool = Depends(verify_admin_session)) -> CredentialListResponse:
    """获取凭证列表 (向后兼容 - 已弃用，请使用 /api/credentials)"""
    return await list_credentials(_)


@router.post("/api/tokens/add", deprecated=True)
async def add_tokens_compat(request: AddCredentialsRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """批量添加凭证 (向后兼容 - 已弃用，请使用 /api/credentials/add)"""
    return await add_credentials(request, _)


@router.post("/api/tokens/delete", deprecated=True)
async def delete_tokens_compat(request: DeleteCredentialsRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """批量删除凭证 (向后兼容 - 已弃用，请使用 /api/credentials/delete)"""
    return await delete_credentials(request, _)


@router.get("/api/credentials/simple")
async def list_credentials_simple(_: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """
    获取简化的凭证列表（用于Chat测试页面选择凭证）
    
    返回凭证的基本信息：credential (脱敏), provider, credential_type, account, status
    """
    try:
        logger.debug("[Admin] 获取简化凭证列表")

        credential_list: List[Dict[str, Any]] = []
        
        # 获取所有 Provider 的凭证
        all_tokens = await credential_manager.get_all_tokens()
        
        for provider, types in all_tokens.items():
            for credential_type, credentials in types.items():
                # 映射凭证类型到前端格式
                frontend_type = credential_type
                if credential_type == "ssoNormal":
                    frontend_type = "sso"
                elif credential_type == "ssoSuper":
                    frontend_type = "ssoSuper"
                
                for credential, data in credentials.items():
                    status = get_credential_status(data, frontend_type)
                    # 只返回有效的凭证（非失效状态）
                    if status != "失效":
                        # 脱敏处理凭证值
                        masked_credential = credential[:8] + "..." + credential[-4:] if len(credential) > 12 else credential[:4] + "..."
                        
                        credential_list.append({
                            "credential": credential,  # 完整凭证值（用于请求）
                            "credential_masked": masked_credential,  # 脱敏显示
                            "credential_type": frontend_type,
                            "provider": provider,
                            "account": data.get("account", ""),
                            "status": status,
                        })

        logger.debug(f"[Admin] 简化凭证列表获取成功: {len(credential_list)}个")
        return {"success": True, "data": credential_list}

    except Exception as e:
        logger.error(f"[Admin] 获取简化凭证列表异常: {e}")
        raise HTTPException(status_code=500, detail={"error": f"获取失败: {e}", "code": "LIST_ERROR"})


@router.post("/api/tokens/tags", deprecated=True)
async def update_token_tags_compat(request: UpdateCredentialTagsRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """更新凭证标签 (向后兼容 - 已弃用，请使用 /api/credentials/tags)"""
    return await update_credential_tags(request, _)


@router.get("/api/tokens/tags/all", deprecated=True)
async def get_all_tags_compat(_: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """获取所有标签 (向后兼容 - 已弃用，请使用 /api/credentials/tags/all)"""
    return await get_all_tags(_)


@router.post("/api/tokens/note", deprecated=True)
async def update_token_note_compat(request: UpdateCredentialNoteRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """更新凭证备注 (向后兼容 - 已弃用，请使用 /api/credentials/note)"""
    return await update_credential_note(request, _)


@router.post("/api/tokens/update", deprecated=True)
async def update_token_value_compat(request: UpdateCredentialValueRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """更新凭证值 (向后兼容 - 已弃用，请使用 /api/credentials/update)"""
    return await update_credential_value(request, _)


@router.post("/api/tokens/test", deprecated=True)
async def test_token_compat(request: TestCredentialRequest, _: bool = Depends(verify_admin_session)) -> Dict[str, Any]:
    """测试凭证可用性 (向后兼容 - 已弃用，请使用 /api/credentials/test)"""
    return await test_credential(request, _)


# === 自动获取凭证 API ===


class AutoFetchGeminiRequest(BaseModel):
    """自动获取 Gemini 凭证请求"""
    headless: bool = False  # 是否无头模式（建议 False）
    timeout: int = 300  # 超时时间（秒）
    auto_save: bool = True  # 是否自动保存到凭证存储
    account: Optional[str] = None  # 可选的账号名称


class AutoFetchGeminiResponse(BaseModel):
    """自动获取 Gemini 凭证响应"""
    success: bool
    message: str
    data: Optional[Dict[str, Any]] = None


@router.post("/api/credentials/auto-fetch/gemini", response_model=AutoFetchGeminiResponse)
async def auto_fetch_gemini_credential(
    request: AutoFetchGeminiRequest,
    _: bool = Depends(verify_admin_session)
) -> AutoFetchGeminiResponse:
    """
    自动获取 Gemini 消费者版凭证

    使用 Playwright 打开浏览器，用户登录 Google 账号后自动提取凭证。

    注意：
    - 需要先安装 Playwright: `playwright install chromium`
    - headless=False 时会打开可见的浏览器窗口
    - 用户需要在浏览器中手动完成登录和 2FA
    - 超时时间建议设置 300 秒以上
    """
    try:
        logger.info("[Admin] 开始自动获取 Gemini 凭证")

        from app.services.browser.gemini_extractor import extract_gemini_credentials

        # 提取凭证
        credentials = await extract_gemini_credentials(
            headless=request.headless,
            timeout=request.timeout,
        )

        if not credentials.get("SECURE_1PSID") or not credentials.get("SNLM0E"):
            return AutoFetchGeminiResponse(
                success=False,
                message="凭证提取失败，请确保已成功登录 Google 账号",
                data=None
            )

        # 自动保存到凭证存储
        if request.auto_save:
            from app.core.credential_storage import CredentialRecord, PROVIDER_GEMINI, CREDENTIAL_TYPE_OAUTH_WEB_C

            # 使用 SECURE_1PSID 作为凭证 key
            credential_key = credentials.get("SECURE_1PSID", "")

            record = CredentialRecord(
                provider=PROVIDER_GEMINI,
                credential_type=CREDENTIAL_TYPE_OAUTH_WEB_C,  # 消费者版
                credential_key=credential_key,
                account=request.account or "",
                status="active",
                note=json.dumps(credentials, ensure_ascii=False),  # 存储完整凭证数据
            )

            storage = credential_manager._ensure_storage()
            credential_id = await storage.add(record)

            logger.info(f"[Admin] Gemini 凭证已保存，ID: {credential_id}")

            return AutoFetchGeminiResponse(
                success=True,
                message="凭证获取并保存成功",
                data={
                    "credential_id": str(credential_id),
                    "credential_key": credential_key[:20] + "...",  # 脱敏显示
                    "has_snlm0e": bool(credentials.get("SNLM0E")),
                    "has_push_id": bool(credentials.get("PUSH_ID")),
                    "model_ids": credentials.get("MODEL_IDS", {}),
                }
            )
        else:
            # 不保存，只返回凭证数据
            return AutoFetchGeminiResponse(
                success=True,
                message="凭证获取成功（未保存）",
                data={
                    "credentials": credentials,
                }
            )

    except RuntimeError as e:
        # Playwright 未安装
        logger.error(f"[Admin] Playwright 未安装: {e}")
        return AutoFetchGeminiResponse(
            success=False,
            message=str(e),
            data={"error_type": "playwright_not_installed"}
        )
    except TimeoutError as e:
        logger.warning(f"[Admin] 凭证获取超时: {e}")
        return AutoFetchGeminiResponse(
            success=False,
            message=f"操作超时: {str(e)}",
            data={"error_type": "timeout"}
        )
    except Exception as e:
        logger.error(f"[Admin] 自动获取 Gemini 凭证异常: {e}")
        return AutoFetchGeminiResponse(
            success=False,
            message=f"获取失败: {str(e)}",
            data={"error_type": "unknown"}
        )
