"""API Key 数据模型"""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field

class ApiKey(BaseModel):
    """对外分发的 API Key

    权限控制支持两种粒度：
    1. 供应商级别 (allowed_providers): 允许使用指定供应商的所有凭证
    2. 凭证级别 (allowed_credentials): 允许使用指定的具体凭证

    优先级：如果 allowed_credentials 不为空，则精确匹配凭证；
           否则检查 allowed_providers；
           如果两者都为空，则允许使用所有凭证。
    """
    key: str = Field(..., description="API Key (e.g. sk-...)")
    name: str = Field(..., description="备注名称")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    status: str = Field(default="active", description="状态: active/disabled")

    # 权限控制 - 供应商级别
    allowed_providers: List[str] = Field(
        default_factory=list,
        description="允许使用的供应商列表 (如 grok, claude, gemini)"
    )

    # 权限控制 - 凭证级别（更细粒度）
    allowed_credentials: List[str] = Field(
        default_factory=list,
        description="允许使用的具体凭证列表 (Credential Value)"
    )
    
    cache_enabled: bool = Field(default=False, description="是否启用上下文缓存 (Context Caching)")
    cache_ttl_seconds: Optional[int] = Field(default=None, description="缓存时长(秒), 如 300(5分钟) 或 3600(1小时)")

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }

class CreateApiKeyRequest(BaseModel):
    """创建 API Key 请求"""
    name: str
    allowed_providers: Optional[List[str]] = []
    allowed_credentials: Optional[List[str]] = []
    cache_enabled: Optional[bool] = False
    cache_ttl_seconds: Optional[int] = None

class UpdateApiKeyRequest(BaseModel):
    """更新 API Key 请求"""
    name: Optional[str] = None
    status: Optional[str] = None
    allowed_providers: Optional[List[str]] = None
    allowed_credentials: Optional[List[str]] = None
    cache_enabled: Optional[bool] = None
    cache_ttl_seconds: Optional[int] = None
