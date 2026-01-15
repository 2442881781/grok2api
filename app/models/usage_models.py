"""用量统计数据模型定义"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class UsageRecord(BaseModel):
    """单条用量记录
    
    记录每次 API 调用的 Token 用量信息，包含时间戳、模型名称和各类 Token 数量。
    """
    id: str = Field(..., description="记录唯一标识 (UUID)")
    timestamp: datetime = Field(..., description="记录时间")
    model: str = Field(..., description="模型名称")
    prompt_tokens: int = Field(..., ge=0, description="输入 token 数")
    completion_tokens: int = Field(..., ge=0, description="输出 token 数")
    total_tokens: int = Field(..., ge=0, description="总 token 数")
    request_id: Optional[str] = Field(default=None, description="请求 ID")
    api_key_name: Optional[str] = Field(default=None, description="使用的 API Key 名称 (用于统计)")

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class ModelUsageSummary(BaseModel):
    """按模型分组的用量汇总"""
    model: str = Field(..., description="模型名称")
    prompt_tokens: int = Field(default=0, ge=0, description="输入 token 总数")
    completion_tokens: int = Field(default=0, ge=0, description="输出 token 总数")
    total_tokens: int = Field(default=0, ge=0, description="总 token 数")
    request_count: int = Field(default=0, ge=0, description="请求次数")


class DateUsageSummary(BaseModel):
    """按日期分组的用量汇总"""
    date: str = Field(..., description="日期 (YYYY-MM-DD)")
    prompt_tokens: int = Field(default=0, ge=0, description="输入 token 总数")
    completion_tokens: int = Field(default=0, ge=0, description="输出 token 总数")
    total_tokens: int = Field(default=0, ge=0, description="总 token 数")
    request_count: int = Field(default=0, ge=0, description="请求次数")


class HourlyUsageSummary(BaseModel):
    """按小时分组的用量汇总"""
    hour: int = Field(..., ge=0, le=23, description="小时 (0-23)")
    prompt_tokens: int = Field(default=0, ge=0, description="输入 token 总数")
    completion_tokens: int = Field(default=0, ge=0, description="输出 token 总数")
    total_tokens: int = Field(default=0, ge=0, description="总 token 数")
    request_count: int = Field(default=0, ge=0, description="请求次数")


class ApiKeyUsageSummary(BaseModel):
    """按 API Key 分组的用量汇总"""
    api_key_name: str = Field(..., description="API Key 名称")
    prompt_tokens: int = Field(default=0, ge=0, description="输入 token 总数")
    completion_tokens: int = Field(default=0, ge=0, description="输出 token 总数")
    total_tokens: int = Field(default=0, ge=0, description="总 token 数")
    request_count: int = Field(default=0, ge=0, description="请求次数")


class UsageSummary(BaseModel):
    """用量汇总

    包含总计统计、按模型分组、按日期分组、按小时分组和按 API Key 分组的用量数据。
    """
    total_prompt_tokens: int = Field(default=0, ge=0, description="总输入 token 数")
    total_completion_tokens: int = Field(default=0, ge=0, description="总输出 token 数")
    total_tokens: int = Field(default=0, ge=0, description="总 token 数")
    total_requests: int = Field(default=0, ge=0, description="总请求次数")
    by_model: dict[str, ModelUsageSummary] = Field(
        default_factory=dict,
        description="按模型分组的用量统计"
    )
    by_date: dict[str, DateUsageSummary] = Field(
        default_factory=dict,
        description="按日期分组的用量统计"
    )
    by_hour: dict[int, HourlyUsageSummary] = Field(
        default_factory=dict,
        description="按小时分组的用量统计 (0-23)"
    )
    by_api_key: dict[str, ApiKeyUsageSummary] = Field(
        default_factory=dict,
        description="按 API Key 分组的用量统计"
    )
