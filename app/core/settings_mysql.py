"""MySQL 结构化配置存储实现"""

import warnings
import orjson
from typing import Dict, Any, Optional, List
from urllib.parse import urlparse, unquote

from app.core.logger import logger


class MysqlSettingsStorage:
    """MySQL 结构化配置存储"""

    CREATE_TABLE_SQL = """
        CREATE TABLE IF NOT EXISTS settings (
            id INT AUTO_INCREMENT PRIMARY KEY COMMENT '主键ID',
            scope VARCHAR(50) NOT NULL COMMENT '配置作用域(global/grok/openai等)',
            setting_key VARCHAR(100) NOT NULL COMMENT '配置键名',
            setting_value TEXT COMMENT '配置值',
            value_type VARCHAR(20) DEFAULT 'string' COMMENT '值类型(string/int/bool/json)',
            description VARCHAR(500) COMMENT '配置说明',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间',
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
            UNIQUE KEY uk_scope_key (scope, setting_key),
            INDEX idx_scope (scope)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='系统配置表'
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

    async def init_db(self, pool=None) -> None:
        """初始化数据库，可复用已有连接池"""
        try:
            if pool:
                self._pool = pool
            else:
                import aiomysql
                parsed = self._parse_url(self.database_url)
                self._pool = await aiomysql.create_pool(
                    host=parsed['host'],
                    port=parsed['port'],
                    user=parsed['user'],
                    password=parsed['password'],
                    db=parsed['db'],
                    charset="utf8mb4",
                    autocommit=True,
                    maxsize=10
                )
            
            await self._create_table()
            logger.info("[SettingsStorage] MySQL 初始化完成")

        except Exception as e:
            logger.error(f"[SettingsStorage] MySQL 初始化失败: {e}")
            raise

    async def _create_table(self) -> None:
        """创建表"""
        async with self._pool.acquire() as conn:
            async with conn.cursor() as cursor:
                with warnings.catch_warnings():
                    warnings.filterwarnings('ignore', message='.*already exists')
                    await cursor.execute(self.CREATE_TABLE_SQL)
                logger.info("[SettingsStorage] settings 表就绪")

    def _convert_value(self, value: str, value_type: str) -> Any:
        """将字符串值转换为对应类型"""
        if value is None:
            return None
        if value_type == 'int':
            return int(value)
        elif value_type == 'bool':
            return value.lower() in ('true', '1', 'yes')
        elif value_type == 'json':
            return orjson.loads(value)
        return value

    def _serialize_value(self, value: Any) -> tuple[str, str]:
        """序列化值，返回 (value_str, value_type)"""
        if isinstance(value, bool):
            return str(value).lower(), 'bool'
        elif isinstance(value, int):
            return str(value), 'int'
        elif isinstance(value, (list, dict)):
            return orjson.dumps(value).decode(), 'json'
        return str(value) if value is not None else '', 'string'

    async def get_all(self, scope: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
        """获取所有配置，按 scope 分组"""
        try:
            sql = "SELECT scope, setting_key, setting_value, value_type FROM settings"
            params = []
            
            if scope:
                sql += " WHERE scope = %s"
                params.append(scope)
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, params)
                    rows = await cursor.fetchall()
                    
                    result: Dict[str, Dict[str, Any]] = {}
                    for row in rows:
                        s, key, value, vtype = row
                        if s not in result:
                            result[s] = {}
                        result[s][key] = self._convert_value(value, vtype)
                    
                    return result
        except Exception as e:
            logger.error(f"[SettingsStorage] 获取配置失败: {e}")
            return {}

    async def get(self, scope: str, key: str) -> Optional[Any]:
        """获取单个配置值"""
        try:
            sql = "SELECT setting_value, value_type FROM settings WHERE scope = %s AND setting_key = %s"
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (scope, key))
                    row = await cursor.fetchone()
                    if row:
                        return self._convert_value(row[0], row[1])
                    return None
        except Exception as e:
            logger.error(f"[SettingsStorage] 获取配置失败: {e}")
            return None

    async def set(self, scope: str, key: str, value: Any, description: str = None) -> bool:
        """设置配置值"""
        try:
            value_str, value_type = self._serialize_value(value)
            
            sql = """
                INSERT INTO settings (scope, setting_key, setting_value, value_type, description)
                VALUES (%s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE 
                    setting_value = VALUES(setting_value),
                    value_type = VALUES(value_type),
                    description = COALESCE(VALUES(description), description)
            """
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (scope, key, value_str, value_type, description))
                    return True
        except Exception as e:
            logger.error(f"[SettingsStorage] 设置配置失败: {e}")
            return False

    async def set_batch(self, scope: str, settings: Dict[str, Any]) -> int:
        """批量设置配置"""
        if not settings:
            return 0
        
        try:
            sql = """
                INSERT INTO settings (scope, setting_key, setting_value, value_type)
                VALUES (%s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE 
                    setting_value = VALUES(setting_value),
                    value_type = VALUES(value_type)
            """
            
            values = []
            for key, value in settings.items():
                value_str, value_type = self._serialize_value(value)
                values.append((scope, key, value_str, value_type))
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.executemany(sql, values)
                    return len(values)
        except Exception as e:
            logger.error(f"[SettingsStorage] 批量设置配置失败: {e}")
            return 0

    async def delete(self, scope: str, key: str) -> bool:
        """删除配置"""
        try:
            sql = "DELETE FROM settings WHERE scope = %s AND setting_key = %s"
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (scope, key))
                    return cursor.rowcount > 0
        except Exception as e:
            logger.error(f"[SettingsStorage] 删除配置失败: {e}")
            return False

    async def delete_scope(self, scope: str) -> int:
        """删除整个 scope 的配置"""
        try:
            sql = "DELETE FROM settings WHERE scope = %s"
            
            async with self._pool.acquire() as conn:
                async with conn.cursor() as cursor:
                    await cursor.execute(sql, (scope,))
                    return cursor.rowcount
        except Exception as e:
            logger.error(f"[SettingsStorage] 删除 scope 配置失败: {e}")
            return 0

    async def to_legacy_format(self) -> Dict[str, Any]:
        """转换为旧格式（兼容现有代码）"""
        return await self.get_all()

    async def from_legacy_format(self, data: Dict[str, Any]) -> int:
        """从旧格式导入"""
        count = 0
        for scope, settings in data.items():
            if isinstance(settings, dict):
                count += await self.set_batch(scope, settings)
        return count

    async def close(self) -> None:
        """关闭连接池"""
        if self._pool:
            self._pool.close()
            await self._pool.wait_closed()
            logger.info("[SettingsStorage] MySQL 连接已关闭")
