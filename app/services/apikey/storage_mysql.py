"""API Key MySQL storage implementation"""

import time
import warnings
import orjson
from typing import List, Optional, Dict, Any
from urllib.parse import urlparse, unquote

from app.core.logger import logger
from app.models.apikey_models import ApiKey

class MysqlApiKeyStorage:
    """API Key MySQL storage"""

    CREATE_TABLE_SQL = """
        CREATE TABLE IF NOT EXISTS api_keys (
            id INT AUTO_INCREMENT PRIMARY KEY,
            `key` VARCHAR(100) NOT NULL,
            name VARCHAR(255) NOT NULL,
            status VARCHAR(20) DEFAULT 'active',
            allowed_providers JSON,
            allowed_credentials JSON,
            cache_enabled TINYINT(1) DEFAULT 0,
            created_at BIGINT NOT NULL,
            updated_at BIGINT NOT NULL,
            UNIQUE KEY uk_key (`key`),
            INDEX idx_status (status)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """

    def __init__(self, database_url: str):
        self.database_url = database_url
        self._pool = None

    def _parse_url(self, url: str) -> Dict[str, Any]:
        """Parse database URL"""
        p = urlparse(url)
        return {
            'user': unquote(p.username) if p.username else "",
            'password': unquote(p.password) if p.password else "",
            'host': p.hostname,
            'port': p.port or 3306,
            'db': p.path[1:] if p.path else "aiproxy2api"
        }

    async def init(self) -> None:
        """Initialize database"""
        try:
            import aiomysql
            
            parsed = self._parse_url(self.database_url)
            logger.info(f"[ApiKeyStorage] MySQL: {parsed['user']}@{parsed['host']}:{parsed['port']}/{parsed['db']}")

            # Create database and table
            await self._create_database(parsed)
            
            # Create pool
            self._pool = await aiomysql.create_pool(
                host=parsed['host'], 
                port=parsed['port'], 
                user=parsed['user'],
                password=parsed['password'], 
                db=parsed['db'], 
                charset="utf8mb4",
                autocommit=True, 
                maxsize=10,
                pool_recycle=3600
            )
            
            await self._create_table()
            logger.info("[ApiKeyStorage] MySQL initialized")

        except ImportError:
            raise Exception("aiomysql not installed")
        except Exception as e:
            logger.error(f"[ApiKeyStorage] MySQL init failed: {e}")
            raise

    async def _create_database(self, parsed: Dict) -> None:
        """Create database if not exists"""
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
        """Create table"""
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cursor:
                with warnings.catch_warnings():
                    warnings.filterwarnings('ignore', message='.*already exists')
                    await cursor.execute(self.CREATE_TABLE_SQL)
                
                # Check and add cache_enabled column if not exists
                try:
                    await cursor.execute("ALTER TABLE api_keys ADD COLUMN cache_enabled TINYINT(1) DEFAULT 0 AFTER allowed_credentials")
                    logger.info("[ApiKeyStorage] Added cache_enabled column to api_keys table")
                except Exception:
                    pass

    def _row_to_model(self, row: tuple) -> ApiKey:
        """Convert row to ApiKey model"""
        allowed_providers = row[4]
        if isinstance(allowed_providers, str):
            allowed_providers = orjson.loads(allowed_providers) if allowed_providers else []
            
        allowed_credentials = row[5]
        if isinstance(allowed_credentials, str):
            allowed_credentials = orjson.loads(allowed_credentials) if allowed_credentials else []

        # Convert timestamp to datetime
        from datetime import datetime
        created_at = datetime.fromtimestamp(row[7] / 1000.0)

        return ApiKey(
            key=row[1],
            name=row[2],
            status=row[3],
            allowed_providers=allowed_providers or [],
            allowed_credentials=allowed_credentials or [],
            cache_enabled=bool(row[6]),
            created_at=created_at
        )

    async def get_all(self) -> List[ApiKey]:
        """Get all keys"""
        try:
            sql = """
                SELECT id, `key`, name, status, allowed_providers, 
                       allowed_credentials, cache_enabled, created_at, updated_at
                FROM api_keys
                ORDER BY created_at DESC
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql)
                    rows = await cursor.fetchall()
                    return [self._row_to_model(row) for row in rows]
        except Exception as e:
            logger.error(f"[ApiKeyStorage] Failed to get all keys: {e}")
            return []

    async def get(self, key: str) -> Optional[ApiKey]:
        """Get single key"""
        try:
            sql = """
                SELECT id, `key`, name, status, allowed_providers, 
                       allowed_credentials, cache_enabled, created_at, updated_at
                FROM api_keys
                WHERE `key` = %s
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (key,))
                    row = await cursor.fetchone()
                    return self._row_to_model(row) if row else None
        except Exception as e:
            logger.error(f"[ApiKeyStorage] Failed to get key: {e}")
            return None

    async def save(self, api_key: ApiKey) -> bool:
        """Save or update key"""
        try:
            now = int(time.time() * 1000)
            
            # Convert datetime to timestamp if needed, but ApiKey has datetime
            # We store as BIGINT (ms) in DB to match other tables
            created_at = int(api_key.created_at.timestamp() * 1000)
            
            sql = """
                INSERT INTO api_keys 
                (`key`, name, status, allowed_providers, allowed_credentials, cache_enabled, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE 
                    name = VALUES(name),
                    status = VALUES(status),
                    allowed_providers = VALUES(allowed_providers),
                    allowed_credentials = VALUES(allowed_credentials),
                    cache_enabled = VALUES(cache_enabled),
                    updated_at = VALUES(updated_at)
            """
            
            providers_json = orjson.dumps(api_key.allowed_providers).decode()
            creds_json = orjson.dumps(api_key.allowed_credentials).decode()
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (
                        api_key.key,
                        api_key.name,
                        api_key.status,
                        providers_json,
                        creds_json,
                        1 if api_key.cache_enabled else 0,
                        created_at,
                        now
                    ))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[ApiKeyStorage] Failed to save key: {e}")
            return False

    async def delete(self, key: str) -> bool:
        """Delete key"""
        try:
            sql = "DELETE FROM api_keys WHERE `key` = %s"
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (key,))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[ApiKeyStorage] Failed to delete key: {e}")
            return False

    async def close(self) -> None:
        """Close connection"""
        if self._pool:
            self._pool.close()
            await self._pool.wait_closed()
            logger.info("[ApiKeyStorage] MySQL closed")
