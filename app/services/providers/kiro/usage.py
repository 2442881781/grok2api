# app/services/providers/kiro/usage.py
"""
Kiro 用量查询服务

通过调用 AWS Q 的 getUsageLimits API 获取用户的用量信息。
"""

import httpx
import uuid
from typing import Optional, Dict, Any
from dataclasses import dataclass

from app.core.logger import logger


# API 端点
USAGE_LIMITS_URL = "https://q.us-east-1.amazonaws.com/getUsageLimits"

# Query 参数
ORIGIN_PARAM = "AI_EDITOR"
RESOURCE_TYPE_PARAM = "AGENTIC_REQUEST"

# HTTP 请求超时（秒）
HTTP_TIMEOUT_SECS = 10

# 低余额阈值 (20%)
LOW_BALANCE_THRESHOLD = 0.2


@dataclass
class UsageInfo:
    """用量信息"""
    subscription_title: str = ""
    usage_limit: float = 0.0
    current_usage: float = 0.0
    balance: float = 0.0
    is_low_balance: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "subscription_title": self.subscription_title,
            "usage_limit": self.usage_limit,
            "current_usage": self.current_usage,
            "balance": self.balance,
            "is_low_balance": self.is_low_balance,
        }


def build_usage_api_url(auth_method: str, profile_arn: Optional[str] = None) -> str:
    """
    构造 API 请求 URL
    
    - Social 认证: 包含 profileArn 参数
    - IdC 认证: 不包含 profileArn 参数
    """
    from urllib.parse import urlencode
    
    params = {
        "origin": ORIGIN_PARAM,
        "resourceType": RESOURCE_TYPE_PARAM,
    }
    
    # Social 认证需要 profileArn
    if auth_method.lower() == "social" and profile_arn:
        params["profileArn"] = profile_arn
    
    return f"{USAGE_LIMITS_URL}?{urlencode(params)}"


def build_request_headers(
    access_token: str,
    kiro_version: str,
    machine_id: str
) -> Dict[str, str]:
    """构造 API 请求头"""
    import platform
    
    os_name = platform.system().lower()
    
    return {
        "Authorization": f"Bearer {access_token}",
        "User-Agent": f"aws-sdk-js/1.0.0 ua/2.1 os/{os_name} lang/python api/codewhispererruntime#1.0.0 m/N,E KiroIDE-{kiro_version}-{machine_id}",
        "x-amz-user-agent": f"aws-sdk-js/1.0.0 KiroIDE-{kiro_version}-{machine_id}",
        "amz-sdk-invocation-id": str(uuid.uuid4()),
        "amz-sdk-request": "attempt=1; max=1",
        "Connection": "close",
    }


def calculate_balance(response_data: Dict[str, Any]) -> UsageInfo:
    """
    从 API 响应计算余额
    
    计算逻辑：
    - 总额度 = Σ(usage_limit + free_trial?.usage_limit + Σ(bonuses[].usage_limit))
    - 总使用 = Σ(current_usage + free_trial?.current_usage + Σ(bonuses[].current_usage))
    - 余额 = 总额度 - 总使用
    """
    total_usage_limit = 0.0
    total_current_usage = 0.0
    
    subscription_info = response_data.get("subscriptionInfo", {})
    usage_breakdown_list = response_data.get("usageBreakdownList", [])
    
    for breakdown in usage_breakdown_list:
        # 基本额度
        total_usage_limit += breakdown.get("usageLimitWithPrecision", 0.0)
        total_current_usage += breakdown.get("currentUsageWithPrecision", 0.0)
        
        # 免费试用额度
        free_trial = breakdown.get("freeTrialInfo")
        if free_trial:
            total_usage_limit += free_trial.get("usageLimitWithPrecision", 0.0)
            total_current_usage += free_trial.get("currentUsageWithPrecision", 0.0)
        
        # 奖励额度
        bonuses = breakdown.get("bonuses", [])
        if bonuses:
            for bonus in bonuses:
                total_usage_limit += bonus.get("usageLimit", 0.0)
                total_current_usage += bonus.get("currentUsage", 0.0)
    
    balance = total_usage_limit - total_current_usage
    
    # 低余额检测
    is_low_balance = False
    if total_usage_limit > 0:
        is_low_balance = (balance / total_usage_limit) < LOW_BALANCE_THRESHOLD
    
    return UsageInfo(
        subscription_title=subscription_info.get("subscriptionTitle", ""),
        usage_limit=total_usage_limit,
        current_usage=total_current_usage,
        balance=balance,
        is_low_balance=is_low_balance,
    )


async def get_usage_limits(
    access_token: str,
    auth_method: str,
    profile_arn: Optional[str],
    machine_id: str,
    kiro_version: str = "0.1.25"
) -> UsageInfo:
    """
    调用 AWS Q getUsageLimits API 获取用量信息
    
    Args:
        access_token: Bearer token
        auth_method: 认证方式 ("social" 或 "idc")
        profile_arn: Social 认证需要的 profileArn
        machine_id: 设备 ID (SHA256 哈希)
        kiro_version: Kiro 版本号
        
    Returns:
        UsageInfo 用量信息
    """
    # 验证参数
    if not access_token:
        raise ValueError("invalid token: missing accessToken")
    
    if not machine_id:
        raise ValueError("invalid machineID: empty")
    
    if auth_method.lower() == "social" and not profile_arn:
        raise ValueError("social auth requires profileArn")
    
    # 构造 URL 和请求头
    url = build_usage_api_url(auth_method, profile_arn)
    headers = build_request_headers(access_token, kiro_version, machine_id)
    
    logger.debug(f"[KiroUsage] 请求用量: auth_method={auth_method}, url={url[:80]}...")
    
    async with httpx.AsyncClient(timeout=HTTP_TIMEOUT_SECS) as client:
        response = await client.get(url, headers=headers)
        
        if response.status_code != 200:
            logger.error(f"[KiroUsage] API 请求失败: {response.status_code} - {response.text[:200]}")
            raise Exception(f"API request failed with status {response.status_code}")
        
        data = response.json()
        return calculate_balance(data)


async def get_usage_limits_safe(
    access_token: str,
    auth_method: str,
    profile_arn: Optional[str],
    machine_id: str,
    kiro_version: str = "0.1.25"
) -> UsageInfo:
    """
    安全地调用 API 获取用量信息
    
    当发生任何错误时，返回空的 UsageInfo 而非抛出异常
    """
    try:
        return await get_usage_limits(
            access_token, auth_method, profile_arn, machine_id, kiro_version
        )
    except Exception as e:
        logger.warning(f"[KiroUsage] 获取用量失败: {e}")
        return UsageInfo()


async def get_credential_usage(credential_json: str) -> UsageInfo:
    """
    从凭证 JSON 获取用量信息
    
    Args:
        credential_json: 凭证 JSON 字符串
        
    Returns:
        UsageInfo 用量信息
    """
    import json
    from app.services.providers.kiro.provider import (
        generate_machine_id_from_credentials,
        KIRO_VERSION,
    )
    
    try:
        creds = json.loads(credential_json)
    except json.JSONDecodeError as e:
        logger.error(f"[KiroUsage] 解析凭证 JSON 失败: {e}")
        return UsageInfo()
    
    access_token = creds.get("accessToken")
    refresh_token = creds.get("refreshToken")
    auth_method = creds.get("authMethod", "social")
    profile_arn = creds.get("profileArn")
    
    # 如果没有 access_token，需要先刷新
    if not access_token:
        logger.warning("[KiroUsage] 凭证缺少 accessToken，需要先刷新")
        return UsageInfo()
    
    # 生成 machine_id
    machine_id = generate_machine_id_from_credentials(
        profile_arn,
        creds.get("clientId")
    )
    
    return await get_usage_limits_safe(
        access_token,
        auth_method,
        profile_arn,
        machine_id,
        KIRO_VERSION
    )
