"""用量统计服务

提供用量数据的记录、查询、汇总和清除功能。
"""

import uuid
from datetime import datetime
from typing import Optional, Tuple, List

from app.core.logger import logger
from app.core.context import get_current_api_key_name
from app.models.usage_models import (
    UsageRecord,
    UsageSummary,
    ModelUsageSummary,
    DateUsageSummary,
    HourlyUsageSummary,
    ApiKeyUsageSummary,
)
from app.services.usage.storage import UsageStorage, get_usage_storage


class UsageStatisticsService:
    """用量统计服务
    
    封装用量数据的业务逻辑，包括记录、查询、汇总和清除操作。
    """

    def __init__(self, storage: Optional[UsageStorage] = None):
        """初始化用量统计服务
        
        Args:
            storage: 存储实例，None 时使用全局单例
        """
        self._storage = storage
        self._initialized = False

    async def _get_storage(self) -> UsageStorage:
        """获取存储实例"""
        if self._storage is not None:
            return self._storage
        return await get_usage_storage()

    async def record_usage(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        request_id: Optional[str] = None,
        api_key_name: Optional[str] = None,
    ) -> None:
        """记录一次 API 调用的用量
        
        Args:
            model: 模型名称
            prompt_tokens: 输入 token 数
            completion_tokens: 输出 token 数
            request_id: 请求 ID（可选）
            api_key_name: 使用的 API Key 名称（可选）
            
        Note:
            记录失败时仅记录日志，不影响调用方
        """
        try:
            # 确保 token 数量非负
            prompt_tokens = max(0, prompt_tokens)
            completion_tokens = max(0, completion_tokens)
            total_tokens = prompt_tokens + completion_tokens

            # 如果未提供 api_key_name，尝试从请求上下文获取
            if api_key_name is None:
                api_key_name = get_current_api_key_name()

            record = UsageRecord(
                id=str(uuid.uuid4()),
                timestamp=datetime.now(),
                model=model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                request_id=request_id,
                api_key_name=api_key_name,
            )

            storage = await self._get_storage()
            await storage.save_record(record)
            
            logger.debug(
                f"[UsageService] 记录用量: model={model}, "
                f"prompt={prompt_tokens}, completion={completion_tokens}, "
                f"total={total_tokens}, api_key={api_key_name}"
            )
        except Exception as e:
            # 记录失败不影响 API 响应 (Requirements 1.5)
            logger.error(f"[UsageService] 记录用量失败: {e}")

    async def get_summary(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        model: Optional[str] = None,
        provider: Optional[str] = None,
    ) -> UsageSummary:
        """获取用量汇总
        
        Args:
            start_date: 开始日期（包含）
            end_date: 结束日期（包含）
            model: 模型名称筛选
            provider: 供应商名称筛选
            
        Returns:
            用量汇总对象，包含总计、按模型分组和按日期分组的统计
        """
        storage = await self._get_storage()
        records = await storage.get_all_records(
            start_date=start_date,
            end_date=end_date,
            model=model,
            provider=provider,
        )

        # 初始化汇总数据
        total_prompt_tokens = 0
        total_completion_tokens = 0
        total_tokens = 0
        total_requests = len(records)
        by_model: dict[str, ModelUsageSummary] = {}
        by_date: dict[str, DateUsageSummary] = {}
        by_hour: dict[int, HourlyUsageSummary] = {}
        by_api_key: dict[str, ApiKeyUsageSummary] = {}

        for record in records:
            # 累加总计
            total_prompt_tokens += record.prompt_tokens
            total_completion_tokens += record.completion_tokens
            total_tokens += record.total_tokens

            # 按模型分组
            if record.model not in by_model:
                by_model[record.model] = ModelUsageSummary(
                    model=record.model,
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    request_count=0,
                )
            model_summary = by_model[record.model]
            by_model[record.model] = ModelUsageSummary(
                model=record.model,
                prompt_tokens=model_summary.prompt_tokens + record.prompt_tokens,
                completion_tokens=model_summary.completion_tokens + record.completion_tokens,
                total_tokens=model_summary.total_tokens + record.total_tokens,
                request_count=model_summary.request_count + 1,
            )

            # 按日期分组
            date_key = record.timestamp.strftime("%Y-%m-%d")
            if date_key not in by_date:
                by_date[date_key] = DateUsageSummary(
                    date=date_key,
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    request_count=0,
                )
            date_summary = by_date[date_key]
            by_date[date_key] = DateUsageSummary(
                date=date_key,
                prompt_tokens=date_summary.prompt_tokens + record.prompt_tokens,
                completion_tokens=date_summary.completion_tokens + record.completion_tokens,
                total_tokens=date_summary.total_tokens + record.total_tokens,
                request_count=date_summary.request_count + 1,
            )

            # 按小时分组
            hour_key = record.timestamp.hour
            if hour_key not in by_hour:
                by_hour[hour_key] = HourlyUsageSummary(
                    hour=hour_key,
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    request_count=0,
                )
            hour_summary = by_hour[hour_key]
            by_hour[hour_key] = HourlyUsageSummary(
                hour=hour_key,
                prompt_tokens=hour_summary.prompt_tokens + record.prompt_tokens,
                completion_tokens=hour_summary.completion_tokens + record.completion_tokens,
                total_tokens=hour_summary.total_tokens + record.total_tokens,
                request_count=hour_summary.request_count + 1,
            )

            # 按 API Key 分组
            api_key_name = record.api_key_name or "unknown"
            if api_key_name not in by_api_key:
                by_api_key[api_key_name] = ApiKeyUsageSummary(
                    api_key_name=api_key_name,
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    request_count=0,
                )
            api_key_summary = by_api_key[api_key_name]
            by_api_key[api_key_name] = ApiKeyUsageSummary(
                api_key_name=api_key_name,
                prompt_tokens=api_key_summary.prompt_tokens + record.prompt_tokens,
                completion_tokens=api_key_summary.completion_tokens + record.completion_tokens,
                total_tokens=api_key_summary.total_tokens + record.total_tokens,
                request_count=api_key_summary.request_count + 1,
            )

        return UsageSummary(
            total_prompt_tokens=total_prompt_tokens,
            total_completion_tokens=total_completion_tokens,
            total_tokens=total_tokens,
            total_requests=total_requests,
            by_model=by_model,
            by_date=by_date,
            by_hour=by_hour,
            by_api_key=by_api_key,
        )

    async def get_records(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        model: Optional[str] = None,
        provider: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Tuple[List[UsageRecord], int]:
        """获取分页记录
        
        Args:
            start_date: 开始日期（包含）
            end_date: 结束日期（包含）
            model: 模型名称筛选
            provider: 供应商名称筛选
            page: 页码（从1开始）
            page_size: 每页记录数
            
        Returns:
            (记录列表, 总记录数)
        """
        storage = await self._get_storage()
        return await storage.get_records(
            start_date=start_date,
            end_date=end_date,
            model=model,
            provider=provider,
            page=page,
            page_size=page_size,
        )

    async def clear_records(
        self,
        before_date: Optional[datetime] = None,
    ) -> int:
        """清除记录
        
        Args:
            before_date: 清除此日期之前的记录，None 表示清除所有
            
        Returns:
            删除的记录数量
        """
        storage = await self._get_storage()
        deleted_count = await storage.clear_records(before_date=before_date)
        logger.info(f"[UsageService] 清除 {deleted_count} 条用量记录")
        return deleted_count


# 全局服务实例
_usage_service: Optional[UsageStatisticsService] = None


async def get_usage_service() -> UsageStatisticsService:
    """获取用量统计服务实例（单例）
    
    Returns:
        UsageStatisticsService 实例
    """
    global _usage_service
    
    if _usage_service is None:
        _usage_service = UsageStatisticsService()
    
    return _usage_service
