# 凭证存储结构化迁移指南

## 背景

原有设计将所有凭证存储在单个 JSON 字段中，存在以下问题：

- **单行 JSON 膨胀**: 大量凭证会导致字段变得巨大
- **无法利用索引**: 查询、过滤都需要全量解析 JSON
- **并发写入冲突**: 每次更新都要读写整个 JSON
- **无法单独管理**: 删除/更新单个凭证效率低

## 新表结构

```sql
CREATE TABLE credentials (
    id INT AUTO_INCREMENT PRIMARY KEY,
    provider VARCHAR(50) NOT NULL,        -- grok, openai, claude, gemini
    credential_type VARCHAR(50) NOT NULL, -- ssoNormal, ssoSuper, keys
    credential_key VARCHAR(500) NOT NULL, -- 凭证值
    status VARCHAR(20) DEFAULT 'active',  -- active, expired, rate_limited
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
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
```

## 优势

- ✅ 每个凭证一行，支持索引查询
- ✅ 可单独更新/删除凭证，无并发冲突
- ✅ 支持按 provider/status/type 高效过滤
- ✅ 避免 JSON 膨胀问题
- ✅ 支持大规模凭证管理（10000+）

## 迁移步骤

### 1. 备份现有数据

```bash
# 备份 JSON 文件
cp data/token.json data/token.json.backup

# 如果使用 MySQL，备份数据库
mysqldump -u root -p aiproxy2api > backup.sql
```

### 2. 运行迁移脚本

```bash
# 设置数据库连接
export DATABASE_URL=mysql://user:password@host:port/database

# 运行迁移
python scripts/migrate_credentials_v2.py
```

### 3. 验证迁移结果

迁移脚本会自动验证并显示统计信息：

```
[验证] 迁移结果统计:
--------------------------------------------------
  grok/ssoNormal: 100 个凭证
  grok/ssoSuper: 50 个凭证
--------------------------------------------------
  总计: 150 个凭证
```

### 4. 更新配置

确保 `config.toml` 配置正确：

```toml
[storage]
mode = "mysql"
database_url = "mysql://user:password@host:port/database"
```

或使用环境变量：

```bash
export STORAGE_MODE=mysql
export DATABASE_URL=mysql://user:password@host:port/database
```

### 5. 重启应用

```bash
# 重启服务
systemctl restart aiproxy2api
# 或
docker-compose restart
```

## 回滚方案

如果需要回滚到旧版本：

1. 恢复备份的 `token.json` 文件
2. 将 `config.toml` 中的 `mode` 改为 `file`
3. 重启应用

## 兼容性说明

- 新版本完全兼容旧的 API 接口
- 文件存储模式仍然可用，内部使用结构化数据
- 旧的 JSON 格式数据会自动迁移

## 新增功能

### 按 Provider 过滤

```python
# 获取指定 provider 的凭证
records = await storage.get_all(provider='grok')

# 获取指定类型的凭证
records = await storage.get_all(provider='grok', credential_type='ssoNormal')

# 获取指定状态的凭证
records = await storage.get_all(status='active')
```

### 单独更新凭证

```python
# 更新标签
await storage.update_tags('grok', 'ssoNormal', 'token_key', ['tag1', 'tag2'])

# 更新备注
await storage.update_note('grok', 'ssoNormal', 'token_key', '这是备注')

# 更新状态
await storage.update_status('grok', 'ssoNormal', 'token_key', 'expired')
```

### 批量操作

```python
# 批量添加
records = [CredentialRecord(...), CredentialRecord(...)]
count = await storage.add_batch(records)

# 批量删除
count = await storage.delete_batch('grok', 'ssoNormal', ['key1', 'key2', 'key3'])
```

### 统计信息

```python
# 获取所有统计
stats = await storage.get_stats()
# {'grok': {'total': 150, 'by_type': {'ssoNormal': 100, 'ssoSuper': 50}, 'by_status': {'active': 140, 'expired': 10}}}

# 按 provider 统计
stats = await storage.get_stats(provider='grok')
```
