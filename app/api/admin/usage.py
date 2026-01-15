"""用量统计 API 端点

提供用量数据的查询、汇总和清除接口。
Requirements: 2.1, 2.2, 5.1
"""

from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Header, Query

from app.core.logger import logger
from app.services.usage.service import get_usage_service


router = APIRouter(tags=["用量统计"])


# === 辅助函数 ===

def _parse_date(date_str: Optional[str], param_name: str, end_of_day: bool = False) -> Optional[datetime]:
    """解析日期字符串为 datetime 对象

    Args:
        date_str: ISO 格式日期字符串 (YYYY-MM-DD 或 YYYY-MM-DDTHH:MM:SS)
        param_name: 参数名称（用于错误消息）
        end_of_day: 如果为 True 且输入为日期格式(无时间)，则设置为当天 23:59:59

    Returns:
        datetime 对象或 None

    Raises:
        HTTPException: 日期格式无效时
    """
    if not date_str:
        return None

    try:
        # 尝试解析完整 ISO 格式
        if "T" in date_str:
            return datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        # 尝试解析日期格式
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        # 如果是结束日期，设置为当天 23:59:59
        if end_of_day:
            dt = dt.replace(hour=23, minute=59, second=59, microsecond=999999)
        return dt
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail={
                "error": f"无效的日期格式: {param_name}",
                "code": "INVALID_DATE_FORMAT",
                "expected": "YYYY-MM-DD 或 YYYY-MM-DDTHH:MM:SS"
            }
        )


# 复用 manage.py 中的会话验证
from app.api.admin.manage import verify_admin_session


# === API 端点 ===

@router.get("/api/usage/summary")
async def get_usage_summary(
    start_date: Optional[str] = Query(None, description="开始日期 (ISO 格式)"),
    end_date: Optional[str] = Query(None, description="结束日期 (ISO 格式)"),
    model: Optional[str] = Query(None, description="模型名称筛选"),
    provider: Optional[str] = Query(None, description="供应商名称筛选"),
    _: bool = Depends(verify_admin_session),
) -> Dict[str, Any]:
    """获取用量汇总
    
    返回总计统计、按模型分组和按日期分组的用量数据。
    
    Requirements: 2.1, 2.5, 2.6
    """
    try:
        logger.debug(
            f"[UsageAPI] 获取用量汇总: start_date={start_date}, "
            f"end_date={end_date}, model={model}, provider={provider}"
        )
        
        # 解析日期参数
        start_dt = _parse_date(start_date, "start_date")
        end_dt = _parse_date(end_date, "end_date", end_of_day=True)

        # 获取汇总数据
        service = await get_usage_service()
        summary = await service.get_summary(
            start_date=start_dt,
            end_date=end_dt,
            model=model,
            provider=provider,
        )
        
        # 转换为可序列化格式
        by_model_dict = {
            k: v.model_dump() for k, v in summary.by_model.items()
        }
        by_date_dict = {
            k: v.model_dump() for k, v in summary.by_date.items()
        }
        by_hour_dict = {
            str(k): v.model_dump() for k, v in summary.by_hour.items()
        }

        logger.debug(
            f"[UsageAPI] 用量汇总获取成功: "
            f"total_requests={summary.total_requests}, "
            f"total_tokens={summary.total_tokens}"
        )

        return {
            "success": True,
            "data": {
                "total_prompt_tokens": summary.total_prompt_tokens,
                "total_completion_tokens": summary.total_completion_tokens,
                "total_tokens": summary.total_tokens,
                "total_requests": summary.total_requests,
                "by_model": by_model_dict,
                "by_date": by_date_dict,
                "by_hour": by_hour_dict,
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[UsageAPI] 获取用量汇总异常: {e}")
        raise HTTPException(
            status_code=500,
            detail={"error": f"获取失败: {e}", "code": "SUMMARY_ERROR"}
        )


@router.get("/api/usage/records")
async def get_usage_records(
    start_date: Optional[str] = Query(None, description="开始日期 (ISO 格式)"),
    end_date: Optional[str] = Query(None, description="结束日期 (ISO 格式)"),
    model: Optional[str] = Query(None, description="模型名称筛选"),
    provider: Optional[str] = Query(None, description="供应商名称筛选"),
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(50, ge=1, le=100, description="每页记录数"),
    _: bool = Depends(verify_admin_session),
) -> Dict[str, Any]:
    """获取分页用量记录
    
    返回分页的用量记录列表和总记录数。
    
    Requirements: 2.2, 2.3, 2.4
    """
    try:
        logger.debug(
            f"[UsageAPI] 获取用量记录: start_date={start_date}, "
            f"end_date={end_date}, model={model}, provider={provider}, "
            f"page={page}, page_size={page_size}"
        )
        
        # 解析日期参数
        start_dt = _parse_date(start_date, "start_date")
        end_dt = _parse_date(end_date, "end_date", end_of_day=True)

        # 获取分页记录
        service = await get_usage_service()
        records, total = await service.get_records(
            start_date=start_dt,
            end_date=end_dt,
            model=model,
            provider=provider,
            page=page,
            page_size=page_size,
        )
        
        # 转换为可序列化格式
        records_list = [record.model_dump() for record in records]
        
        # 计算分页信息
        total_pages = (total + page_size - 1) // page_size if total > 0 else 1
        
        logger.debug(
            f"[UsageAPI] 用量记录获取成功: "
            f"count={len(records)}, total={total}, page={page}/{total_pages}"
        )
        
        return {
            "success": True,
            "data": {
                "records": records_list,
                "total": total,
                "page": page,
                "page_size": page_size,
                "total_pages": total_pages,
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[UsageAPI] 获取用量记录异常: {e}")
        raise HTTPException(
            status_code=500,
            detail={"error": f"获取失败: {e}", "code": "RECORDS_ERROR"}
        )


@router.delete("/api/usage/clear")
async def clear_usage_records(
    before_date: Optional[str] = Query(None, description="清除此日期之前的记录 (ISO 格式)"),
    _: bool = Depends(verify_admin_session),
) -> Dict[str, Any]:
    """清除用量记录
    
    清除指定日期之前的记录，或清除所有记录。
    
    Requirements: 5.1, 5.2
    """
    try:
        logger.debug(f"[UsageAPI] 清除用量记录: before_date={before_date}")
        
        # 解析日期参数
        before_dt = _parse_date(before_date, "before_date")
        
        # 清除记录
        service = await get_usage_service()
        deleted_count = await service.clear_records(before_date=before_dt)
        
        message = (
            f"成功清除 {deleted_count} 条记录"
            if before_dt is None
            else f"成功清除 {before_dt.strftime('%Y-%m-%d')} 之前的 {deleted_count} 条记录"
        )
        
        logger.debug(f"[UsageAPI] 用量记录清除成功: deleted_count={deleted_count}")
        
        return {
            "success": True,
            "message": message,
            "data": {
                "deleted_count": deleted_count,
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[UsageAPI] 清除用量记录异常: {e}")
        raise HTTPException(
            status_code=500,
            detail={"error": f"清除失败: {e}", "code": "CLEAR_ERROR"}
        )
