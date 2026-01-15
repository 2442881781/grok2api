"""用量统计 MySQL 存储层

提供基于 MySQL 的用量记录持久化存储。
"""

import warnings
from datetime import datetime
from typing import List, Optional, Tuple, Dict, Any
from urllib.parse import urlparse, unquote

from app.core.logger import logger
from app.models.usage_models import UsageRecord
from app.services.usage.storage import UsageStorage


class MySQLUsageStorage(UsageStorage):
    """MySQL 用量存储实现"""

    def __init__(self, database_url: str):
        self.database_url = database_url
        self._pool = None

    def _parse_url(self, url: str) -> Dict[str, Any]:
        """解析数据库 URL"""
        p = urlparse(url)
        return {
            'user': unquote(p.username) if p.username else "",
            'password': unquote(p.password) if p.password else "",
            'host': p.hostname,
            'port': p.port or 3306,
            'db': p.path[1:] if p.path else "aiproxy2api"
        }

    async def init(self) -> None:
        """初始化 MySQL 连接池"""
        try:
            import aiomysql
            
            parsed = self._parse_url(self.database_url)
            
            # 创建连接池
            self._pool = await aiomysql.create_pool(
                host=parsed['host'], 
                port=parsed['port'], 
                user=parsed['user'],
                password=parsed['password'], 
                db=parsed['db'], 
                charset="utf8mb4",
                autocommit=True, 
                maxsize=20,
                pool_recycle=3600
            )
            
            # 自动创建表
            await self._create_table()
            
            logger.info("[UsageStorage] MySQL 存储层初始化完成")
        except Exception as e:
            logger.error(f"[UsageStorage] MySQL 初始化失败: {e}")
            raise

    async def _create_table(self) -> None:
        """创建用量记录表"""
        sql = """
            CREATE TABLE IF NOT EXISTS usage_records (
                id VARCHAR(36) NOT NULL COMMENT '主键 ID (UUID)',
                timestamp DATETIME NOT NULL COMMENT '记录时间',
                model VARCHAR(100) NOT NULL COMMENT '模型名称 (provider/model)',
                prompt_tokens INT DEFAULT 0 COMMENT '输入 Token 数量',
                completion_tokens INT DEFAULT 0 COMMENT '输出 Token 数量',
                total_tokens INT DEFAULT 0 COMMENT '总 Token 数量',
                request_id VARCHAR(100) NULL COMMENT '请求 ID',
                PRIMARY KEY (id),
                INDEX idx_timestamp (timestamp),
                INDEX idx_model (model),
                INDEX idx_request_id (request_id)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='API 调用用量统计表'
        """
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cursor:
                import warnings
                with warnings.catch_warnings():
                    warnings.filterwarnings('ignore', message='.*already exists')
                    await cursor.execute(sql)


    async def close(self) -> None:
        """关闭连接池"""
        if self._pool:
            self._pool.close()
            await self._pool.wait_closed()
            logger.info("[UsageStorage] MySQL 连接已关闭")

    def _row_to_record(self, row: tuple) -> UsageRecord:
        """将数据库行转换为 UsageRecord"""
        return UsageRecord(
            id=row[0],
            timestamp=row[1],
            model=row[2],
            prompt_tokens=row[3],
            completion_tokens=row[4],
            total_tokens=row[5],
            request_id=row[6],
        )

    async def save_record(self, record: UsageRecord) -> None:
        """保存单条用量记录"""
        try:
            sql = """
                INSERT INTO usage_records 
                (id, timestamp, model, prompt_tokens, completion_tokens, total_tokens, request_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (
                        record.id,
                        record.timestamp,
                        record.model,
                        record.prompt_tokens,
                        record.completion_tokens,
                        record.total_tokens,
                        record.request_id,
                    ))
            
            logger.debug(f"[UsageStorage] 保存用量记录成功: {record.id}")
        except Exception as e:
            logger.error(f"[UsageStorage] 保存用量记录失败: {e}")
            raise

    def _build_query_conditions(
        self,
        start_date: Optional[datetime],
        end_date: Optional[datetime],
        model: Optional[str],
        provider: Optional[str],
    ) -> Tuple[str, List[Any]]:
        """构建查询条件"""
        conditions = ["1=1"]
        params = []
        
        if start_date:
            conditions.append("timestamp >= %s")
            params.append(start_date)
        
        if end_date:
            conditions.append("timestamp <= %s")
            params.append(end_date)
            
        if model:
            conditions.append("model = %s")
            params.append(model)
            
        if provider:
            conditions.append("model LIKE %s")
            params.append(f"{provider}/%")
            
        return " AND ".join(conditions), params

    async def get_records(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        model: Optional[str] = None,
        provider: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Tuple[List[UsageRecord], int]:
        """获取分页记录"""
        try:
            where_clause, params = self._build_query_conditions(
                start_date, end_date, model, provider
            )
            
            # 获取总数
            count_sql = f"SELECT COUNT(*) FROM usage_records WHERE {where_clause}"
            
            # 获取数据
            data_sql = f"""
                SELECT id, timestamp, model, prompt_tokens, 
                       completion_tokens, total_tokens, request_id 
                FROM usage_records 
                WHERE {where_clause}
                ORDER BY timestamp DESC
                LIMIT %s OFFSET %s
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    # 查询总数
                    await cursor.execute(count_sql, params)
                    total = (await cursor.fetchone())[0]
                    
                    if total == 0:
                        return [], 0
                    
                    # 查询数据
                    offset = (page - 1) * page_size
                    query_params = params + [page_size, offset]
                    await cursor.execute(data_sql, query_params)
                    rows = await cursor.fetchall()
                    
                    records = [self._row_to_record(row) for row in rows]
                    return records, total
                    
        except Exception as e:
            logger.error(f"[UsageStorage] 获取用量记录失败: {e}")
            return [], 0

    async def get_all_records(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        model: Optional[str] = None,
        provider: Optional[str] = None,
    ) -> List[UsageRecord]:
        """获取所有符合条件的记录（用于汇总）"""
        try:
            where_clause, params = self._build_query_conditions(
                start_date, end_date, model, provider
            )
            
            sql = f"""
                SELECT id, timestamp, model, prompt_tokens, 
                       completion_tokens, total_tokens, request_id 
                FROM usage_records 
                WHERE {where_clause}
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, params)
                    rows = await cursor.fetchall()
                    return [self._row_to_record(row) for row in rows]
                    
        except Exception as e:
            logger.error(f"[UsageStorage] 获取汇总记录失败: {e}")
            return []

    async def clear_records(
        self,
        before_date: Optional[datetime] = None,
    ) -> int:
        """清除记录"""
        try:
            if before_date is None:
                sql = "DELETE FROM usage_records"
                params = []
            else:
                sql = "DELETE FROM usage_records WHERE timestamp < %s"
                params = [before_date]
                
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, params)
                    return cursor.rowcount
                    
        except Exception as e:
            logger.error(f"[UsageStorage] 清除记录失败: {e}")
            return 0
