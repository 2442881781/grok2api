#!/usr/bin/env python3
"""
数据迁移脚本 - 将现有 JSON 数据迁移到 MySQL

使用方法:
    python scripts/migrate_to_mysql.py

环境变量:
    DATABASE_URL: MySQL 连接字符串 (mysql://user:pass@host:port/db)
"""

import asyncio
import sys
import os
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parents[1]
sys.path.insert(0, str(project_root))

import orjson
import toml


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


async def create_tables(host: str, port: int, user: str, password: str, db: str) -> bool:
    """创建数据表"""
    try:
        import aiomysql
        
        conn = await aiomysql.connect(
            host=host, port=port, user=user, password=password, db=db,
            charset="utf8mb4", autocommit=True, connect_timeout=10
        )
        
        tables = {
            "credentials": """
                CREATE TABLE IF NOT EXISTS credentials (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    data JSON NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """,
            "settings": """
                CREATE TABLE IF NOT EXISTS settings (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    data JSON NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        }
        
        async with conn.cursor() as cursor:
            for table_name, sql in tables.items():
                await cursor.execute(sql)
                print(f"[迁移] 表 '{table_name}' 已创建")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"[错误] 创建表失败: {e}")
        return False


async def migrate_data(host: str, port: int, user: str, password: str, db: str) -> bool:
    """迁移数据"""
    try:
        import aiomysql
        
        data_dir = project_root / "data"
        token_file = data_dir / "token.json"
        config_file = data_dir / "setting.toml"
        
        conn = await aiomysql.connect(
            host=host, port=port, user=user, password=password, db=db,
            charset="utf8mb4", autocommit=True, connect_timeout=10
        )
        
        # 迁移凭证数据
        if token_file.exists():
            with open(token_file, "r", encoding="utf-8") as f:
                token_data = orjson.loads(f.read())
            
            async with conn.cursor() as cursor:
                # 检查是否已有数据
                await cursor.execute("SELECT COUNT(*) FROM credentials")
                count = (await cursor.fetchone())[0]
                
                json_data = orjson.dumps(token_data).decode()
                
                if count > 0:
                    await cursor.execute(
                        "UPDATE credentials SET data = %s WHERE id = 1",
                        (json_data,)
                    )
                    print(f"[迁移] 凭证数据已更新 (已存在 {count} 条记录)")
                else:
                    await cursor.execute(
                        "INSERT INTO credentials (data) VALUES (%s)",
                        (json_data,)
                    )
                    print("[迁移] 凭证数据已插入")
            
            # 统计迁移的凭证数量
            total_credentials = 0
            for provider, types in token_data.items():
                if isinstance(types, dict):
                    for token_type, tokens in types.items():
                        if isinstance(tokens, dict):
                            total_credentials += len(tokens)
            print(f"[迁移] 共迁移 {total_credentials} 个凭证")
        else:
            print("[迁移] 未找到 token.json，跳过凭证迁移")
        
        # 迁移配置数据
        if config_file.exists():
            with open(config_file, "r", encoding="utf-8") as f:
                config_data = toml.load(f)
            
            async with conn.cursor() as cursor:
                # 检查是否已有数据
                await cursor.execute("SELECT COUNT(*) FROM settings")
                count = (await cursor.fetchone())[0]
                
                json_data = orjson.dumps(config_data).decode()
                
                if count > 0:
                    await cursor.execute(
                        "UPDATE settings SET data = %s WHERE id = 1",
                        (json_data,)
                    )
                    print(f"[迁移] 配置数据已更新 (已存在 {count} 条记录)")
                else:
                    await cursor.execute(
                        "INSERT INTO settings (data) VALUES (%s)",
                        (json_data,)
                    )
                    print("[迁移] 配置数据已插入")
        else:
            print("[迁移] 未找到 setting.toml，跳过配置迁移")
        
        conn.close()
        return True
        
    except Exception as e:
        print(f"[错误] 数据迁移失败: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    """主函数"""
    print("=" * 50)
    print("AiProxy2Api 数据迁移工具")
    print("=" * 50)
    
    # MySQL 连接配置
    host = "154.37.222.126"
    port = 30306
    user = "root"
    password = "admin123456"
    db = "aiproxy2api"
    
    # 也支持从环境变量读取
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
    print("[步骤 1/3] 测试 MySQL 连接...")
    if not await test_mysql_connection(host, port, user, password, db):
        print("\n[失败] 无法连接到 MySQL，请检查连接配置")
        return False
    
    # 2. 创建表
    print("\n[步骤 2/3] 创建数据表...")
    if not await create_tables(host, port, user, password, db):
        print("\n[失败] 无法创建数据表")
        return False
    
    # 3. 迁移数据
    print("\n[步骤 3/3] 迁移数据...")
    if not await migrate_data(host, port, user, password, db):
        print("\n[失败] 数据迁移失败")
        return False
    
    print("\n" + "=" * 50)
    print("[成功] 数据迁移完成!")
    print("=" * 50)
    print("\n下一步:")
    print("1. 设置环境变量:")
    print(f"   export STORAGE_MODE=mysql")
    print(f"   export DATABASE_URL=mysql://{user}:{password}@{host}:{port}/{db}")
    print("\n2. 重启应用")
    
    return True


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)
