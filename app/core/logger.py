"""全局日志模块 - 基于 Loguru"""

import sys
from pathlib import Path
from loguru import logger

from app.core.config import setting


def _filter_mcp_logs(record: dict) -> bool:
    """过滤 MCP 和 SSE 的冗余日志"""
    name = record.get("name", "")
    level = record["level"].name
    msg = record["message"]
    
    # 过滤 SSE DEBUG 日志
    if name == "sse_starlette.sse" and level == "DEBUG":
        patterns = ["chunk: b'", "Got event:", "Closing"]
        if any(p in msg for p in patterns):
            return False
    
    # 过滤 MCP streamable_http DEBUG 日志
    if "mcp.server.streamable_http" in name and level == "DEBUG":
        return False
    
    return True


def setup_logger():
    """配置 Loguru 日志系统"""
    # 移除默认 handler
    logger.remove()
    
    # 配置
    log_dir = Path(__file__).parents[2] / "logs"
    log_dir.mkdir(exist_ok=True)
    log_level = setting.global_config.get("log_level", "INFO").upper()
    log_file = log_dir / "app.log"
    
    # 日志格式
    fmt = "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    file_fmt = "{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}"
    
    # 控制台输出（彩色）
    logger.add(
        sys.stdout,
        format=fmt,
        level=log_level,
        filter=_filter_mcp_logs,
        colorize=True,
    )
    
    # 文件输出（轮转 + 异步）
    logger.add(
        log_file,
        format=file_fmt,
        level=log_level,
        filter=_filter_mcp_logs,
        rotation="10 MB",
        retention="7 days",
        compression="zip",
        enqueue=True,  # 异步写入
        encoding="utf-8",
    )
    
    # 抑制第三方库日志
    logger.disable("asyncio")
    logger.disable("mcp")
    logger.disable("fastmcp")


# 初始化
setup_logger()

# 导出 logger 实例
__all__ = ["logger"]
