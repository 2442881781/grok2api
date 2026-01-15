"""迁移用量数据脚本 - 从 JSON 文件迁移到 MySQL

此脚本将 data/usage.json 中的用量数据迁移到 MySQL 数据库中。
Requirements: 5.1 (Data Persistence)
"""

import sys
import asyncio
import os
from pathlib import Path
from datetime import datetime

# 添加项目根目录到 Python 路径
sys.path.append(str(Path(__file__).parents[1]))

from app.core.config import setting
from app.services.usage.storage import FileUsageStorage
from app.services.usage.storage_mysql import MySQLUsageStorage
from app.core.logger import logger, setup_logger

async def migrate():
    """执行迁移"""
    # 强制设置日志级别
    setup_logger()
    
    print("🚀 开始迁移用量数据...")
    
    # 1. 检查文件存储
    data_dir = Path(__file__).parents[1] / "data"
    file_storage = FileUsageStorage(data_dir)
    await file_storage.init()
    
    # 获取所有记录
    records = await file_storage.get_all_records()
    print(f"📄 发现本地记录: {len(records)} 条")
    
    if not records:
        print("⚠️ 没有数据需要迁移")
        await file_storage.close()
        return

    # 2. 连接 MySQL 存储
    # 获取配置中的数据库 URL
    database_url = setting.grok_config.get("database_url") # 实际上可能在 providers 或其他地方，这里直接读取
    
    # 优先使用环境变量
    env_db_url = os.getenv("DATABASE_URL")
    if env_db_url:
        database_url = env_db_url
    
    # 尝试从 config.toml 读取
    if not database_url:
        import toml
        config_file = Path(__file__).parents[1] / "config.toml"
        if config_file.exists():
            try:
                config = toml.load(config_file)
                database_url = config.get("storage", {}).get("database_url")
            except Exception:
                pass
    
    if not database_url:
        print("❌ 错误: 未找到 MySQL 配置 (DATABASE_URL)")
        return

    print(f"🔗 连接数据库: {database_url.split('@')[-1]}") # 简单的脱敏显示
    
    try:
        mysql_storage = MySQLUsageStorage(database_url)
        await mysql_storage.init()
    except Exception as e:
        print(f"❌ 数据库连接失败: {e}")
        return

    # 3. 批量迁移
    print("📦 开始写入数据...")
    count = 0
    skipped = 0
    errors = 0
    
    for record in records:
        try:
            # 检查是否已存在（简单的去重策略：这里我们假设 ID 不冲突，直接插入，通过捕获异常处理重复）
            # 由于 MySQLUsageStorage.save_record 是单条插入且没有 "ON DUPLICATE KEY UPDATE"
            # 我们可以先简单地逐条尝试。为了效率，可以改进 MySQLStorage 的 save 方法或直接在这里写批量 SQL。
            # 这里为了复用逻辑，先逐条插入。
            
            # 先简单查询是否存在
            existing_records, _ = await mysql_storage.get_records(page=1, page_size=1)
            # 这不是有效的去重，因为 get_records 是分页的。
            # 更好的方式是依靠数据库的主键约束，捕获 IntegrityError。
            
            await mysql_storage.save_record(record)
            count += 1
            if count % 100 == 0:
                print(f"  - 已处理: {count}/{len(records)}")
                
        except Exception as e:
            if "Duplicate entry" in str(e):
                skipped += 1
            else:
                print(f"  ❌ 插入失败 (ID: {record.id}): {e}")
                errors += 1
    
    print("-" * 30)
    print(f"✅ 迁移完成!")
    print(f"📊 统计:")
    print(f"  - 总记录数: {len(records)}")
    print(f"  - 成功写入: {count}")
    print(f"  - 跳过重复: {skipped}")
    print(f"  - 写入失败: {errors}")
    
    await file_storage.close()
    await mysql_storage.close()

if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(migrate())
