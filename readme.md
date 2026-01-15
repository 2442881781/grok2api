# Grok2API

基于 **FastAPI** 重构的 Grok2API，全面适配最新 Web 调用格式，支持流式对话、图像生成、图像编辑、联网搜索、深度思考，号池并发与自动负载均衡一体化。


<br>

## 使用说明

### 调用次数与配额

- **普通账号（Basic）**：免费使用 **80 次 / 20 小时**
- **Super 账号**：配额待定（作者未测）
- 系统自动负载均衡各账号调用次数，可在**管理页面**实时查看用量与状态

### 图像生成功能

- 在对话内容中输入如“给我画一个月亮”自动触发图片生成
- 每次以 **Markdown 格式返回两张图片**，共消耗 4 次额度
- **注意：Grok 的图片直链受 403 限制，系统自动缓存图片到本地。必须正确设置 `Base Url` 以确保图片能正常显示！**

### 视频生成功能
- 选择 `grok-imagine-0.9` 模型，传入图片和提示词即可（方式和 OpenAI 的图片分析调用格式一致）
- 返回格式为 `<video src="{full_video_url}" controls="controls"></video>`
- **注意：Grok 的视频直链受 403 限制，系统自动缓存图片到本地。必须正确设置 `Base Url` 以确保视频能正常显示！**

```
curl https://你的服务器地址/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $GROK2API_API_KEY" \
  -d '{
    "model": "grok-imagine-0.9",
    "messages": [
      {
        "role": "user",
        "content": [
          {
            "type": "text",
            "text": "让太阳升起来"
          },
          {
            "type": "image_url",
            "image_url": {
              "url": "https://your-image.jpg"
            }
          }
        ]
      }
    ]
  }'
```

### 关于 `x_statsig_id`

- `x_statsig_id` 是 Grok 用于反机器人的 Token，有逆向资料可参考
- **建议新手勿修改配置，保留默认值即可**
- 尝试用 Camoufox 绕过 403 自动获 id，但 grok 现已限制非登陆的`x_statsig_id`，故弃用，采用固定值以兼容所有请求

<br>

## 如何部署

### 本地开发

```bash
# 安装依赖
uv sync

# 启动后端（热部署模式，修改代码自动重启）
uvicorn main:app --host 0.0.0.0 --port 8001 --reload
1
# 启动前端
cd web && npm install && npm run dev
```

### docker-compose

```yaml
services:
  grok2api:
    image: ghcr.io/chenyme/grok2api:latest
    ports:
      - "8000:8000"
    volumes:
      - grok_data:/app/data
      - ./logs:/app/logs
    environment:
      # =====存储模式: file, mysql 或 redis=====
      - STORAGE_MODE=file
      # =====数据库连接 URL (仅在STORAGE_MODE=mysql或redis时需要)=====
      # - DATABASE_URL=mysql://user:password@host:3306/grok2api

      ## MySQL格式: mysql://user:password@host:port/database
      ## Redis格式: redis://host:port/db 或 redis://user:password@host:port/db (SSL: rediss://)

volumes:
  grok_data:
```

### 配置方式

#### 方式一：配置文件（推荐本地开发）

在项目根目录创建 `config.toml` 文件：

```toml
[storage]
# 存储模式: file, mysql, redis
mode = "file"

# MySQL/Redis 连接字符串 (mode 为 mysql 或 redis 时必填)
# MySQL: mysql://user:password@host:port/database
# Redis: redis://[:password@]host:port/db
database_url = "mysql://user:password@host:3306/database"
```

#### 方式二：环境变量（推荐 Docker 部署）

| 环境变量      | 必填 | 说明                                    | 示例 |
|---------------|------|-----------------------------------------|------|
| STORAGE_MODE  | 否   | 存储模式：file/mysql/redis               | file |
| DATABASE_URL  | 否   | 数据库连接URL（MySQL/Redis模式时必需）   | mysql://user:pass@host:3306/db |

> 注意：环境变量优先级高于配置文件

**存储模式：**
- `file`: 本地文件存储（默认）
- `mysql`: MySQL数据库存储，需设置DATABASE_URL
- `redis`: Redis缓存存储，需设置DATABASE_URL

### 数据迁移

如需将现有数据迁移到 MySQL，可使用迁移脚本：

```bash
# 运行迁移脚本（默认连接配置在脚本中）
python scripts/migrate_to_mysql.py

# 或通过环境变量指定数据库
DATABASE_URL=mysql://user:pass@host:port/db python scripts/migrate_to_mysql.py
```

迁移完成后，设置环境变量启用 MySQL 存储：
```bash
export STORAGE_MODE=mysql
export DATABASE_URL=mysql://user:pass@host:port/db
```

<br>

## 快速接入

### 1. OpenAI 兼容格式（适用于 IDE 插件、ChatGPT 客户端等）

```
Base URL: http://你的服务器地址/v1
API Key: 在管理后台设置的 api_key
```

**模型名格式**：`provider/model`，如 `grok/grok-4.1`、`gemini/gemini-2.5-flash`

### 2. Gemini 原生格式（适用于 Google GenAI SDK）

```
Base URL: http://你的服务器地址/gemini/v1beta
API Key: 在管理后台设置的 api_key
```

直接使用 Gemini 官方 SDK，无需修改代码。

**注意**：此端点不支持上下文缓存功能。

### 3. Vertex Gemini 原生格式（支持上下文缓存）

```
Base URL: http://你的服务器地址/vertex-gemini/v1beta
API Key: 在管理后台设置的 api_key
```

专门用于 Vertex Gemini 的原生 API，**支持上下文缓存功能**。

**模型名格式**：直接使用模型名，如 `gemini-2.5-flash`（无需添加 `vertex-gemini/` 前缀）

**上下文缓存支持**：
- 使用 `cache_name` 参数指定缓存
- 使用 `use_cache: true` 自动选择可用缓存

示例：
```bash
curl -X POST "http://localhost:8001/vertex-gemini/v1beta/models/gemini-2.5-flash:generateContent" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -d '{
    "contents": [{"role": "user", "parts": [{"text": "你好"}]}],
    "cache_name": "my-cache-name"  // 或 "use_cache": true
  }'
```

---

## 接口文档

<details>
<summary>OpenAI 兼容接口</summary>

| 方法  | 端点                         | 描述                               |
|-------|------------------------------|------------------------------------|
| POST  | `/v1/chat/completions`       | 创建聊天对话（流式/非流式）         |
| GET   | `/v1/models`                 | 获取全部支持模型                   |

</details>

<details>
<summary>Gemini 原生接口</summary>

| 方法  | 端点                                          | 描述                     |
|-------|-----------------------------------------------|--------------------------|
| POST  | `/gemini/v1beta/models/{model}:generateContent`      | 文本生成（非流式）        |
| POST  | `/gemini/v1beta/models/{model}:streamGenerateContent`| 文本生成（流式）          |
| POST  | `/gemini/v1beta/models/{model}:embedContent`         | 文本嵌入                 |

**注意**：此端点不支持上下文缓存功能。

</details>

<details>
<summary>Vertex Gemini 原生接口（支持上下文缓存）</summary>

| 方法  | 端点                                                  | 描述                     | 上下文缓存 |
|-------|-------------------------------------------------------|--------------------------|------------|
| POST  | `/vertex-gemini/v1beta/models/{model}:generateContent`      | 文本生成（非流式）        | ✅         |
| POST  | `/vertex-gemini/v1beta/models/{model}:streamGenerateContent`| 文本生成（流式）          | ✅         |
| POST  | `/vertex-gemini/v1beta/models/{model}:embedContent`         | 文本嵌入                 | ❌         |

**上下文缓存使用方法**：

在请求体中添加以下参数之一：
- `cache_name`: 指定要使用的缓存名称
- `use_cache`: `true` - 自动选择可用的缓存

示例：
```json
{
  "contents": [{"role": "user", "parts": [{"text": "你好"}]}],
  "cache_name": "my-cache-name"
}
```

或

```json
{
  "contents": [{"role": "user", "parts": [{"text": "你好"}]}],
  "use_cache": true
}
```

</details>

<details>
<summary>Gemini 原生 API 进阶功能</summary>

#### Function Calling (工具调用)

支持自动执行函数调用，例如当模型返回 `dalle.text2im` 时自动生成图片：

```bash
# 启用自动工具执行
curl -X POST "http://localhost:8001/gemini/v1beta/models/gemini-2.5-flash:generateContent" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -d '{
    "model": "gemini-2.5-flash",
    "contents": "帮我画一只戴帽子的猫",
    "auto_execute_tools": true
  }'
```

当 `auto_execute_tools: true` 时，后端会：
1. 检测模型返回的 `function_call`（如 `dalle.text2im`）
2. 自动执行对应函数（如调用 Imagen 生成图片）
3. 将结果发回模型获取最终响应

#### 图片生成

直接调用 Imagen API 生成图片：

```bash
curl -X POST "http://localhost:8001/gemini/v1beta/images:generate" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -d '{
    "prompt": "新中式简约风格卧室，落地窗，竹林景观，禅意美学",
    "number_of_images": 1,
    "aspect_ratio": "16:9"
  }'
```

#### Interactions API (Beta)

Interactions API 是 Gemini 的新一代有状态会话接口，支持多轮对话、长时间运行任务（如 Deep Research）和服务端状态管理。

| 方法   | 端点                                          | 描述                     | 认证 |
|--------|-----------------------------------------------|--------------------------|------|
| POST   | `/gemini/v1beta/interactions`                 | 创建新的互动（非流式）    | ✅   |
| POST   | `/gemini/v1beta/interactions:stream`          | 创建新的互动（流式）      | ✅   |
| GET    | `/gemini/v1beta/interactions/{id}`            | 获取互动状态              | ✅   |
| POST   | `/gemini/v1beta/interactions/{id}:cancel`     | 取消运行中的互动          | ✅   |
| DELETE | `/gemini/v1beta/interactions/{id}`            | 删除互动                  | ✅   |

##### Interactions API 请求示例

```bash
# 创建互动
curl -X POST "http://localhost:8001/gemini/v1beta/interactions" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -d '{
    "model": "gemini-2.5-flash",
    "inputs": [{"type": "text", "text": "你好，请介绍一下你自己"}]
  }'

# 多轮对话（使用 previous_interaction_id）
curl -X POST "http://localhost:8001/gemini/v1beta/interactions" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -d '{
    "model": "gemini-2.5-flash",
    "inputs": [{"type": "text", "text": "那法国的首都呢？"}],
    "previous_interaction_id": "v1_xxx..."
  }'

# Deep Research Agent
curl -X POST "http://localhost:8001/gemini/v1beta/interactions" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -d '{
    "model": "gemini-2.5-flash",
    "inputs": [{"type": "text", "text": "研究一下量子计算的最新进展"}],
    "agent": {"type": "deep-research"}
  }'
```

</details>

<details>
<summary>管理与统计接口（展开查看更多）</summary>

| 方法  | 端点                    | 描述               | 认证 |
|-------|-------------------------|--------------------|------|
| GET   | /login                  | 管理员登录页面     | ❌   |
| GET   | /manage                 | 管理控制台页面     | ❌   |
| POST  | /api/login              | 管理员登录认证     | ❌   |
| POST  | /api/logout             | 管理员登出         | ✅   |
| GET   | /api/credentials        | 获取凭证列表       | ✅   |
| POST  | /api/credentials/add    | 批量添加凭证       | ✅   |
| POST  | /api/credentials/delete | 批量删除凭证       | ✅   |
| GET   | /api/settings           | 获取系统配置       | ✅   |
| POST  | /api/settings           | 更新系统配置       | ✅   |
| GET   | /api/cache/size         | 获取缓存大小       | ✅   |
| POST  | /api/cache/clear        | 清理所有缓存       | ✅   |
| POST  | /api/cache/clear/images | 清理图片缓存       | ✅   |
| POST  | /api/cache/clear/videos | 清理视频缓存       | ✅   |
| GET   | /api/stats              | 获取统计信息       | ✅   |
| POST  | /api/credentials/tags   | 更新凭证标签       | ✅   |
| POST  | /api/credentials/note   | 更新凭证备注       | ✅   |
| POST  | /api/credentials/test   | 测试凭证可用性     | ✅   |
| GET   | /api/credentials/tags/all | 获取所有标签列表 | ✅   |
| GET   | /api/storage/mode       | 获取存储模式信息    | ✅   |

</details>

<br>

## 可用模型一览

| 模型名称               | 计次   | 账户类型      | 图像生成/编辑 | 深度思考 | 联网搜索 | 视频生成 |
|------------------------|--------|--------------|--------------|----------|----------|----------|
| `grok-4.1`             | 1      | Basic/Super  | ✅           | ✅       | ✅       | ❌       |
| `grok-4.1-thinking`    | 1      | Basic/Super  | ✅           | ✅       | ✅       | ❌       |
| `grok-imagine-0.9`     | -      | Basic/Super  | ✅           | ❌       | ❌       | ✅       |
| `grok-4-fast`          | 1      | Basic/Super  | ✅           | ✅       | ✅       | ❌       |
| `grok-4-fast-expert`   | 4      | Basic/Super  | ✅           | ✅       | ✅       | ❌       |
| `grok-4-expert`        | 4      | Basic/Super  | ✅           | ✅       | ✅       | ❌       |
| `grok-4-heavy`         | 1      | Super        | ✅           | ✅       | ✅       | ❌       |
| `grok-3-fast`          | 1      | Basic/Super  | ✅           | ❌       | ✅       | ❌       |

<br>

## 配置参数说明

> 服务启动后，登录 `/login` 管理后台进行参数配置

| 参数名                     | 作用域  | 必填 | 说明                                    | 默认值 |
|----------------------------|---------|------|-----------------------------------------|--------|
| admin_username             | global  | 否   | 管理后台登录用户名                      | "admin"|
| admin_password             | global  | 否   | 管理后台登录密码                        | "admin"|
| log_level                  | global  | 否   | 日志级别：DEBUG/INFO/...                | "INFO" |
| image_mode                 | global  | 否   | 图片返回模式：url/base64                | "url"  |
| image_cache_max_size_mb    | global  | 否   | 图片缓存最大容量(MB)                     | 512    |
| video_cache_max_size_mb    | global  | 否   | 视频缓存最大容量(MB)                     | 1024   |
| base_url                   | global  | 否   | 服务基础URL/图片访问基准                 | ""     |
| api_key                    | grok    | 否   | API 密钥（可选加强安全）                | ""     |
| proxy_url                  | grok    | 否   | HTTP代理服务器地址                      | ""     |
| stream_chunk_timeout       | grok    | 否   | 流式分块超时时间(秒)                     | 120    |
| stream_first_response_timeout | grok | 否   | 流式首次响应超时时间(秒)                 | 30     |
| stream_total_timeout       | grok    | 否   | 流式总超时时间(秒)                       | 600    |
| cf_clearance               | grok    | 否   | Cloudflare安全令牌                      | ""     |
| x_statsig_id               | grok    | 是   | 反机器人唯一标识符                      | "ZTpUeXBlRXJyb3I6IENhbm5vdCByZWFkIHByb3BlcnRpZXMgb2YgdW5kZWZpbmVkIChyZWFkaW5nICdjaGlsZE5vZGVzJyk=" |
| filtered_tags              | grok    | 否   | 过滤响应标签（逗号分隔）                | "xaiartifact,xai:tool_usage_card,grok:render" |
| show_thinking              | grok    | 否   | 显示思考过程 true(显示)/false(隐藏)     | true   |
| temporary                  | grok    | 否   | 会话模式 true(临时)/false               | true   |

<br>

## ⚠️ 注意事项

本项目仅供学习与研究，请遵守相关使用条款！

<br>

> 本项目基于以下项目学习重构，特别感谢：[LINUX DO](https://linux.do)、[VeroFess/grok2api](https://github.com/VeroFess/grok2api)、[xLmiler/grok2api_python](https://github.com/xLmiler/grok2api_python)