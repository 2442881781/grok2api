#!/usr/bin/env python3
"""
凭证数据迁移脚本 V2 - 将 JSON 数据迁移到结构化 MySQL 表

使用方法:
    python scripts/migrate_credentials_v2.py

环境变量:
    DATABASE_URL: MySQL 连接字符串 (mysql://user:pass@host:port/db)

迁移内容:
    1. 从 data/token.json 读取旧格式数据
    2. 创建新的结构化 credentials 表
    3. 将每个凭证作为单独一行插入
    4. 保留所有元数据（标签、备注、状态等）
"""

import asyncio
import sys
import os
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parents[1]
sys.path.insert(0, str(project_root))

import orjson


async def test_mysql_connection(host: str, port: int, user: str, password: str, db: str) -> bool:
    """测试 MySQL 连接"""
    try:
        import aiomysql
        
        print(f"[迁移] 测试连接: {user}@{host}:{port}/{db}")
        
        # 先连接不指定数据库，创建数据库
        conn = await aiomysql.connect(
            host=host, port=port, user=user, password=password,
            charset="utf8mb4", autocommit=True, connect_timeout=10
        )
        
        async with conn.cursor() as cursor:
            await cursor.execute(
                f"CREATE DATABASE IF NOT EXISTS `{db}` "
                f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
            )
            print(f"[迁移] 数据库 '{db}' 已就绪")
        
        conn.close()
        
        # 连接到指定数据库
        conn = await aiomysql.connect(
            host=host, port=port, user=user, password=password, db=db,
            charset="utf8mb4", autocommit=True, connect_timeout=10
        )
        
        async with conn.cursor() as cursor:
            await cursor.execute("SELECT 1")
            result = await cursor.fetchone()
            if result and result[0] == 1:
                print("[迁移] MySQL 连接成功!")
                conn.close()
                return True
        
        conn.close()
        return False
        
    except ImportError:
        print("[错误] aiomysql 未安装，请运行: pip install aiomysql")
        return False
    except Exception as e:
        print(f"[错误] MySQL 连接失败: {e}")
        return False


async def create_structured_table(host: str, port: int, user: str, password: str, db: str) -> bool:
    """创建结构化凭证表"""
    try:
        import aiomysql
        
        conn = await aiomysql.connect(
            host=host, port=port, user=user, password=password, db=db,
            charset="utf8mb4", autocommit=True, connect_timeout=10
        )
        
        # 新的结构化表
        create_table_sql = """
            CREATE TABLE IF NOT EXISTS credentials (
                id INT AUTO_INCREMENT PRIMARY KEY,
                provider VARCHAR(50) NOT NULL,
                credential_type VARCHAR(50) NOT NULL,
                credential_key VARCHAR(500) NOT NULL,
                status VARCHAR(20) DEFAULT 'active',
                failed_count INT DEFAULT 0,
                last_failure_time BIGINT NULL,
                last_failure_reason VARCHAR(500) NULL,
                remaining_queries INT DEFAULT -1,
                heavy_remaining_queries INT DEFAULT -1,
                tags JSON,
                note TEXT,
                created_at BIGINT NOT NULL,
                updated_at BIGINT NOT NULL,
                UNIQUE KEY uk_credential (provider, credential_type, credential_key(255)),
                INDEX idx_provider_status (provider, status),
                INDEX idx_provider_type (provider, credential_type)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
        
        async with conn.cursor() as cursor:
            await cursor.execute(create_table_sql)
            print("[迁移] 结构化 credentials 表已创建")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"[错误] 创建表失败: {e}")
        return False


async def backup_old_table(host: str, port: int, user: str, password: str, db: str) -> bool:
    """备份旧的 credentials 表（如果存在）"""
    try:
        import aiomysql
        
        conn = await aiomysql.connect(
            host=host, port=port, user=user, password=password, db=db,
            charset="utf8mb4", autocommit=True, connect_timeout=10
        )
        
        async with conn.cursor() as cursor:
            # 检查旧表是否存在
            await cursor.execute("""
                SELECT COUNT(*) FROM information_schema.tables 
                WHERE table_schema = %s AND table_name = 'credentials_old_json'
            """, (db,))
            result = await cursor.fetchone()
            
            if result[0] == 0:
                # 检查是否有旧的 JSON 格式表
                await cursor.execute("""
                    SELECT COUNT(*) FROM information_schema.columns 
                    WHERE table_schema = %s AND table_name = 'credentials' AND column_name = 'data'
                """, (db,))
                has_old_table = (await cursor.fetchone())[0] > 0
                
                if has_old_table:
                    # 重命名旧表
                    await cursor.execute("RENAME TABLE credentials TO credentials_old_json")
                    print("[迁移] 旧表已备份为 credentials_old_json")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"[警告] 备份旧表失败: {e}")
        return True  # 继续执行


async def migrate_data(host: str, port: int, user: str, password: str, db: str) -> bool:
    """迁移数据"""
    try:
        import aiomysql
        import time
        
        data_dir = project_root / "data"
        token_file = data_dir / "token.json"
        
        if not token_file.exists():
            print("[迁移] 未找到 token.json，跳过数据迁移")
            return True
        
        # 读取 JSON 数据
        with open(token_file, "r", encoding="utf-8") as f:
            token_data = orjson.loads(f.read())
        
        # 迁移旧格式
        if "ssoNormal" in token_data or "ssoSuper" in token_data:
            print("[迁移] 检测到旧格式数据，正在转换...")
            token_data = {
                "grok": {
                    "ssoNormal": token_data.get("ssoNormal", {}),
                    "ssoSuper": token_data.get("ssoSuper", {}),
                },
                "openai": {"keys": token_data.get("openai", {}).get("keys", {})},
                "claude": {"keys": token_data.get("claude", {}).get("keys", {})},
                "gemini": {"keys": token_data.get("gemini", {}).get("keys", {})},
            }
        
        conn = await aiomysql.connect(
            host=host, port=port, user=user, password=password, db=db,
            charset="utf8mb4", autocommit=True, connect_timeout=10
        )
        
        # 准备插入数据
        insert_sql = """
            INSERT INTO credentials 
            (provider, credential_type, credential_key, status, failed_count,
             last_failure_time, last_failure_reason, remaining_queries,
             heavy_remaining_queries, tags, note, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE 
                status = VALUES(status),
                failed_count = VALUES(failed_count),
                tags = VALUES(tags),
                note = VALUES(note),
                updated_at = VALUES(updated_at)
        """
        
        now = int(time.time() * 1000)
        total_count = 0
        
        async with conn.cursor() as cursor:
            for provider, types in token_data.items():
                if not isinstance(types, dict):
                    continue
                
                for credential_type, tokens in types.items():
                    if not isinstance(tokens, dict):
                        continue
                    
                    for credential_key, data in tokens.items():
                        if not isinstance(data, dict):
                            continue
                        
                        tags = data.get("tags", [])
                        tags_json = orjson.dumps(tags).decode() if tags else "[]"
                        
                        created_at = data.get("createdTime", now)
                        
                        await cursor.execute(insert_sql, (
                            provider,
                            credential_type,
                            credential_key,
                            data.get("status", "active"),
                            data.get("failedCount", 0),
                            data.get("lastFailureTime"),
                            data.get("lastFailureReason"),
                            data.get("remainingQueries", -1),
                            data.get("heavyremainingQueries", -1),
                            tags_json,
                            data.get("note", ""),
                            created_at,
                            now,
                        ))
                        total_count += 1
        
        conn.close()
        print(f"[迁移] 成功迁移 {total_count} 个凭证")
        return True
        
    except Exception as e:
        print(f"[错误] 数据迁移失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def verify_migration(host: str, port: int, user: str, password: str, db: str) -> bool:
    """验证迁移结果"""
    try:
        import aiomysql
        
        conn = await aiomysql.connect(
            host=host, port=port, user=user, password=password, db=db,
            charset="utf8mb4", autocommit=True, connect_timeout=10
        )
        
        async with conn.cursor() as cursor:
            # 统计各 provider 的凭证数量
            await cursor.execute("""
                SELECT provider, credential_type, COUNT(*) as count
                FROM credentials
                GROUP BY provider, credential_type
                ORDER BY provider, credential_type
            """)
            rows = await cursor.fetchall()
            
            print("\n[验证] 迁移结果统计:")
            print("-" * 50)
            total = 0
            for provider, ctype, count in rows:
                print(f"  {provider}/{ctype}: {count} 个凭证")
                total += count
            print("-" * 50)
            print(f"  总计: {total} 个凭证")
            
            # 检查索引
            await cursor.execute("SHOW INDEX FROM credentials")
            indexes = await cursor.fetchall()
            print(f"\n[验证] 索引数量: {len(indexes)}")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"[错误] 验证失败: {e}")
        return False


async def main():
    """主函数"""
    print("=" * 60)
    print("AiProxy2Api 凭证数据迁移工具 V2")
    print("将 JSON 格式迁移到结构化 MySQL 表")
    print("=" * 60)
    
    # MySQL 连接配置
    host = "127.0.0.1"
    port = 3306
    user = "root"
    password = ""
    db = "aiproxy2api"
    
    # 从环境变量读取
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        from urllib.parse import urlparse, unquote
        parsed = urlparse(database_url)
        host = parsed.hostname or host
        port = parsed.port or port
        user = unquote(parsed.username) if parsed.username else user
        password = unquote(parsed.password) if parsed.password else password
        db = parsed.path[1:] if parsed.path else db
    
    print(f"\n目标数据库: {user}@{host}:{port}/{db}\n")
    
    # 1. 测试连接
    print("[步骤 1/5] 测试 MySQL 连接...")
    if not await test_mysql_connection(host, port, user, password, db):
        print("\n[失败] 无法连接到 MySQL，请检查连接配置")
        return False
    
    # 2. 备份旧表
    print("\n[步骤 2/5] 备份旧表...")
    await backup_old_table(host, port, user, password, db)
    
    # 3. 创建新表
    print("\n[步骤 3/5] 创建结构化表...")
    if not await create_structured_table(host, port, user, password, db):
        print("\n[失败] 无法创建数据表")
        return False
    
    # 4. 迁移数据
    print("\n[步骤 4/5] 迁移数据...")
    if not await migrate_data(host, port, user, password, db):
        print("\n[失败] 数据迁移失败")
        return False
    
    # 5. 验证迁移
    print("\n[步骤 5/5] 验证迁移结果...")
    if not await verify_migration(host, port, user, password, db):
        print("\n[警告] 验证失败，请手动检查")
    
    print("\n" + "=" * 60)
    print("[成功] 数据迁移完成!")
    print("=" * 60)
    print("\n新表结构优势:")
    print("  ✓ 每个凭证一行，支持索引查询")
    print("  ✓ 可单独更新/删除凭证")
    print("  ✓ 支持按 provider/status 过滤")
    print("  ✓ 避免 JSON 膨胀和并发冲突")
    print("\n下一步:")
    print("1. 确保环境变量已设置:")
    print(f"   export STORAGE_MODE=mysql")
    print(f"   export DATABASE_URL=mysql://{user}:{password}@{host}:{port}/{db}")
    print("\n2. 重启应用")
    
    return True


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
