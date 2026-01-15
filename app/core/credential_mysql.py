"""MySQL 结构化凭证存储实现"""

import time
import warnings
import orjson
from typing import Dict, Any, Optional, List
from urllib.parse import urlparse, unquote

from app.core.logger import logger
from app.core.credential_storage import BaseCredentialStorage, CredentialRecord


class MysqlCredentialStorage(BaseCredentialStorage):
    """MySQL 结构化凭证存储"""

    # 建表 SQL
    CREATE_TABLE_SQL = """
        CREATE TABLE IF NOT EXISTS credentials (
            id INT AUTO_INCREMENT PRIMARY KEY,
            provider VARCHAR(50) NOT NULL,
            credential_type VARCHAR(50) NOT NULL,
            credential_key VARCHAR(500) NOT NULL,
            account VARCHAR(200) NULL,
            status VARCHAR(20) DEFAULT 'active',
            failed_count INT DEFAULT 0,
            last_failure_time BIGINT NULL,
            last_failure_reason VARCHAR(500) NULL,
            remaining_queries INT DEFAULT -1,
            heavy_remaining_queries INT DEFAULT -1,
            tags JSON,
            note TEXT,
            cache_enabled TINYINT(1) DEFAULT 0,
            created_at BIGINT NOT NULL,
            updated_at BIGINT NOT NULL,
            UNIQUE KEY uk_credential (provider, credential_type, credential_key(255)),
            INDEX idx_provider_status (provider, status),
            INDEX idx_provider_type (provider, credential_type)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """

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

    async def init_db(self) -> None:
        """初始化数据库"""
        try:
            import aiomysql
            
            parsed = self._parse_url(self.database_url)
            logger.info(f"[CredentialStorage] MySQL: {parsed['user']}@{parsed['host']}:{parsed['port']}/{parsed['db']}")

            # 创建数据库
            await self._create_database(parsed)
            
            # 创建连接池，增加 pool_recycle 防止连接超时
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
            
            # 创建表
            await self._create_table()
            logger.info("[CredentialStorage] MySQL 初始化完成 (pool_recycle=3600)")

        except ImportError:
            raise Exception("aiomysql 未安装，请运行: pip install aiomysql")
        except Exception as e:
            logger.error(f"[CredentialStorage] MySQL 初始化失败: {e}")
            raise

    async def _create_database(self, parsed: Dict) -> None:
        """创建数据库"""
        import aiomysql
        
        pool = await aiomysql.create_pool(
            host=parsed['host'], 
            port=parsed['port'], 
            user=parsed['user'],
            password=parsed['password'], 
            charset="utf8mb4", 
            autocommit=True, 
            maxsize=1
        )

        try:
            async with pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    with warnings.catch_warnings():
                        warnings.filterwarnings('ignore', message='.*database exists')
                        await cursor.execute(
                            f"CREATE DATABASE IF NOT EXISTS `{parsed['db']}` "
                            f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                        )
        finally:
            pool.close()
            await pool.wait_closed()

    async def _create_table(self) -> None:
        """创建表"""
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cursor:
                with warnings.catch_warnings():
                    warnings.filterwarnings('ignore', message='.*already exists')
                    await cursor.execute(self.CREATE_TABLE_SQL)
                logger.info("[CredentialStorage] credentials 表就绪")

    def _row_to_record(self, row: tuple) -> CredentialRecord:
        """将数据库行转换为 CredentialRecord"""
        tags = row[11]
        if isinstance(tags, str):
            tags = orjson.loads(tags) if tags else []
        
        return CredentialRecord(
            id=row[0],
            provider=row[1],
            credential_type=row[2],
            credential_key=row[3],
            account=row[4] or "",
            status=row[5],
            failed_count=row[6],
            last_failure_time=row[7],
            last_failure_reason=row[8],
            remaining_queries=row[9],
            heavy_remaining_queries=row[10],
            tags=tags or [],
            note=row[12] or "",
            cache_enabled=bool(row[13]) if row[13] is not None else False,
            created_at=row[14],
            updated_at=row[15],
        )

    async def get_all(
        self, 
        provider: Optional[str] = None,
        credential_type: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[CredentialRecord]:
        """获取凭证列表"""
        # 增加重试机制，应对 MySQL 连接丢失
        for attempt in range(2):
            try:
                sql = """
                    SELECT id, provider, credential_type, credential_key, account, status,
                           failed_count, last_failure_time, last_failure_reason,
                           remaining_queries, heavy_remaining_queries, tags, note,
                           cache_enabled, created_at, updated_at
                    FROM credentials WHERE 1=1
                """
                params = []
                
                if provider:
                    sql += " AND provider = %s"
                    params.append(provider)
                if credential_type:
                    sql += " AND credential_type = %s"
                    params.append(credential_type)
                if status:
                    sql += " AND status = %s"
                    params.append(status)
                
                sql += " ORDER BY created_at DESC"
                
                async with self._pool.acquire() as conn:
                    async with conn.cursor() as cursor:
                        await cursor.execute(sql, params)
                        rows = await cursor.fetchall()
                        return [self._row_to_record(row) for row in rows]
            except Exception as e:
                # 检查是否是连接相关错误
                if attempt == 0 and ("Lost connection" in str(e) or "gone away" in str(e) or "2013" in str(e)):
                    logger.warning(f"[CredentialStorage] MySQL 连接异常，正在重试: {e}")
                    continue
                logger.error(f"[CredentialStorage] 获取凭证列表失败: {e}")
                return []

    async def get_by_key(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str
    ) -> Optional[CredentialRecord]:
        """根据 key 获取单个凭证"""
        try:
            sql = """
                SELECT id, provider, credential_type, credential_key, account, status,
                       failed_count, last_failure_time, last_failure_reason,
                       remaining_queries, heavy_remaining_queries, tags, note,
                       cache_enabled, created_at, updated_at
                FROM credentials 
                WHERE provider = %s AND credential_type = %s AND credential_key = %s
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (provider, credential_type, credential_key))
                    row = await cursor.fetchone()
                    return self._row_to_record(row) if row else None
        except Exception as e:
            logger.error(f"[CredentialStorage] 获取凭证失败: {e}")
            return None

    async def add(self, record: CredentialRecord) -> int:
        """添加凭证，返回 ID"""
        try:
            now = int(time.time() * 1000)
            sql = """
                INSERT INTO credentials 
                (provider, credential_type, credential_key, account, status, failed_count,
                 last_failure_time, last_failure_reason, remaining_queries,
                 heavy_remaining_queries, tags, note, cache_enabled, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE updated_at = VALUES(updated_at)
            """
            
            tags_json = orjson.dumps(record.tags).decode() if record.tags else "[]"
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (
                        record.provider,
                        record.credential_type,
                        record.credential_key,
                        record.account,
                        record.status,
                        record.failed_count,
                        record.last_failure_time,
                        record.last_failure_reason,
                        record.remaining_queries,
                        record.heavy_remaining_queries,
                        tags_json,
                        record.note,
                        1 if record.cache_enabled else 0,
                        record.created_at or now,
                        now,
                    ))
                    return cursor.lastrowid
        except Exception as e:
            logger.error(f"[CredentialStorage] 添加凭证失败: {e}")
            return 0

    async def add_batch(self, records: List[CredentialRecord]) -> int:
        """批量添加凭证，返回成功数量"""
        if not records:
            return 0
        
        try:
            now = int(time.time() * 1000)
            sql = """
                INSERT INTO credentials 
                (provider, credential_type, credential_key, account, status, failed_count,
                 last_failure_time, last_failure_reason, remaining_queries,
                 heavy_remaining_queries, tags, note, cache_enabled, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE updated_at = VALUES(updated_at)
            """
            
            values = []
            for record in records:
                tags_json = orjson.dumps(record.tags).decode() if record.tags else "[]"
                values.append((
                    record.provider,
                    record.credential_type,
                    record.credential_key,
                    record.account,
                    record.status,
                    record.failed_count,
                    record.last_failure_time,
                    record.last_failure_reason,
                    record.remaining_queries,
                    record.heavy_remaining_queries,
                    tags_json,
                    record.note,
                    1 if record.cache_enabled else 0,
                    record.created_at or now,
                    now,
                ))
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.executemany(sql, values)
                    return cursor.rowcount
        except Exception as e:
            logger.error(f"[CredentialStorage] 批量添加凭证失败: {e}")
            return 0

    async def update(self, record: CredentialRecord) -> bool:
        """更新凭证"""
        try:
            now = int(time.time() * 1000)
            sql = """
                UPDATE credentials SET
                    account = %s,
                    status = %s,
                    failed_count = %s,
                    last_failure_time = %s,
                    last_failure_reason = %s,
                    remaining_queries = %s,
                    heavy_remaining_queries = %s,
                    tags = %s,
                    note = %s,
                    cache_enabled = %s,
                    updated_at = %s
                WHERE provider = %s AND credential_type = %s AND credential_key = %s
            """
            
            tags_json = orjson.dumps(record.tags).decode() if record.tags else "[]"
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (
                        record.account,
                        record.status,
                        record.failed_count,
                        record.last_failure_time,
                        record.last_failure_reason,
                        record.remaining_queries,
                        record.heavy_remaining_queries,
                        tags_json,
                        record.note,
                        1 if record.cache_enabled else 0,
                        now,
                        record.provider,
                        record.credential_type,
                        record.credential_key,
                    ))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[CredentialStorage] 更新凭证失败: {e}")
            return False

    async def delete(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str
    ) -> bool:
        """删除凭证"""
        try:
            sql = """
                DELETE FROM credentials 
                WHERE provider = %s AND credential_type = %s AND credential_key = %s
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (provider, credential_type, credential_key))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[CredentialStorage] 删除凭证失败: {e}")
            return False

    async def delete_batch(
        self, 
        provider: str, 
        credential_type: str, 
        credential_keys: List[str]
    ) -> int:
        """批量删除凭证，返回删除数量"""
        if not credential_keys:
            return 0
        
        try:
            placeholders = ','.join(['%s'] * len(credential_keys))
            sql = f"""
                DELETE FROM credentials 
                WHERE provider = %s AND credential_type = %s 
                AND credential_key IN ({placeholders})
            """
            
            params = [provider, credential_type] + credential_keys
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, params)
                    return cursor.rowcount
        except Exception as e:
            logger.error(f"[CredentialStorage] 批量删除凭证失败: {e}")
            return 0

    async def update_status(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        status: str
    ) -> bool:
        """更新凭证状态"""
        try:
            now = int(time.time() * 1000)
            sql = """
                UPDATE credentials SET status = %s, updated_at = %s
                WHERE provider = %s AND credential_type = %s AND credential_key = %s
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (status, now, provider, credential_type, credential_key))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[CredentialStorage] 更新状态失败: {e}")
            return False

    async def update_tags(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        tags: List[str]
    ) -> bool:
        """更新凭证标签"""
        try:
            now = int(time.time() * 1000)
            tags_json = orjson.dumps(tags).decode()
            sql = """
                UPDATE credentials SET tags = %s, updated_at = %s
                WHERE provider = %s AND credential_type = %s AND credential_key = %s
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (tags_json, now, provider, credential_type, credential_key))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[CredentialStorage] 更新标签失败: {e}")
            return False

    async def update_note(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        note: str
    ) -> bool:
        """更新凭证备注"""
        try:
            now = int(time.time() * 1000)
            sql = """
                UPDATE credentials SET note = %s, updated_at = %s
                WHERE provider = %s AND credential_type = %s AND credential_key = %s
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (note, now, provider, credential_type, credential_key))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[CredentialStorage] 更新备注失败: {e}")
            return False

    async def update_account(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        account: str
    ) -> bool:
        """更新凭证账号"""
        try:
            now = int(time.time() * 1000)
            sql = """
                UPDATE credentials SET account = %s, updated_at = %s
                WHERE provider = %s AND credential_type = %s AND credential_key = %s
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (account, now, provider, credential_type, credential_key))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[CredentialStorage] 更新账号失败: {e}")
            return False

    async def update_cache_enabled(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        cache_enabled: bool
    ) -> bool:
        """更新凭证缓存启用状态（仅对 Vertex AI 凭证有效）"""
        try:
            now = int(time.time() * 1000)
            sql = """
                UPDATE credentials SET cache_enabled = %s, updated_at = %s
                WHERE provider = %s AND credential_type = %s AND credential_key = %s
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (1 if cache_enabled else 0, now, provider, credential_type, credential_key))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[CredentialStorage] 更新缓存启用状态失败: {e}")
            return False

    async def update_key(
        self, 
        provider: str, 
        credential_type: str, 
        old_key: str,
        new_key: str
    ) -> bool:
        """更新凭证 key"""
        try:
            now = int(time.time() * 1000)
            sql = """
                UPDATE credentials SET credential_key = %s, updated_at = %s
                WHERE provider = %s AND credential_type = %s AND credential_key = %s
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (new_key, now, provider, credential_type, old_key))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[CredentialStorage] 更新 key 失败: {e}")
            return False

    async def record_failure(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        reason: str
    ) -> bool:
        """记录失败"""
        try:
            now = int(time.time() * 1000)
            sql = """
                UPDATE credentials SET 
                    failed_count = failed_count + 1,
                    last_failure_time = %s,
                    last_failure_reason = %s,
                    updated_at = %s
                WHERE provider = %s AND credential_type = %s AND credential_key = %s
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (now, reason, now, provider, credential_type, credential_key))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[CredentialStorage] 记录失败失败: {e}")
            return False

    async def reset_failure(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str
    ) -> bool:
        """重置失败计数"""
        try:
            now = int(time.time() * 1000)
            sql = """
                UPDATE credentials SET 
                    failed_count = 0,
                    last_failure_time = NULL,
                    last_failure_reason = NULL,
                    updated_at = %s
                WHERE provider = %s AND credential_type = %s AND credential_key = %s
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (now, provider, credential_type, credential_key))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[CredentialStorage] 重置失败计数失败: {e}")
            return False

    async def update_queries(
        self, 
        provider: str, 
        credential_type: str, 
        credential_key: str,
        remaining: int,
        heavy_remaining: int
    ) -> bool:
        """更新查询次数"""
        try:
            now = int(time.time() * 1000)
            sql = """
                UPDATE credentials SET 
                    remaining_queries = %s,
                    heavy_remaining_queries = %s,
                    updated_at = %s
                WHERE provider = %s AND credential_type = %s AND credential_key = %s
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (remaining, heavy_remaining, now, provider, credential_type, credential_key))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[CredentialStorage] 更新查询次数失败: {e}")
            return False

    async def get_stats(
        self, 
        provider: Optional[str] = None
    ) -> Dict[str, Any]:
        """获取统计信息"""
        try:
            sql = """
                SELECT 
                    provider,
                    credential_type,
                    status,
                    COUNT(*) as count
                FROM credentials
            """
            params = []
            
            if provider:
                sql += " WHERE provider = %s"
                params.append(provider)
            
            sql += " GROUP BY provider, credential_type, status"
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, params)
                    rows = await cursor.fetchall()
                    
                    stats: Dict[str, Any] = {}
                    for row in rows:
                        p, ct, st, count = row
                        if p not in stats:
                            stats[p] = {"total": 0, "by_type": {}, "by_status": {}}
                        
                        stats[p]["total"] += count
                        
                        if ct not in stats[p]["by_type"]:
                            stats[p]["by_type"][ct] = 0
                        stats[p]["by_type"][ct] += count
                        
                        if st not in stats[p]["by_status"]:
                            stats[p]["by_status"][st] = 0
                        stats[p]["by_status"][st] += count
                    
                    return stats
        except Exception as e:
            logger.error(f"[CredentialStorage] 获取统计失败: {e}")
            return {}

    async def close(self) -> None:
        """关闭连接池"""
        if self._pool:
            self._pool.close()
            await self._pool.wait_closed()
            logger.info("[CredentialStorage] MySQL 连接已关闭")
