"""AiProxy2Api"""

import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import orjson
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.core.logger import logger
from app.core.exception import register_exception_handlers
from app.core.credential_manager import credential_manager as storage_credential_manager
from app.core.config import setting
from app.core.model_storage import model_storage_manager, MySQLModelStorage
from app.services.grok.token import token_manager
from app.services.token.manager_v2 import credential_manager
from app.services.providers import init_providers
from app.api.v1.chat import router as chat_router
from app.api.v1.models import router as models_router
from app.api.v1.images import router as images_router
from app.api.v1.image_generations import router as image_gen_router
from app.api.admin.manage import router as admin_router
from app.api.admin.usage import router as usage_router
from app.api.admin.providers import router as providers_router
from app.api.admin.models import router as models_admin_router
from app.api.admin.apikeys import router as apikeys_router
from app.api.admin.providers_config import router as providers_config_router
from app.api.admin.cache import router as cache_router
from app.api.oauth import router as oauth_router, validate_oauth_config
from app.services.mcp import mcp
from app.services.apikey.service import api_key_service

# 0. 兼容性检测
try:
    if sys.platform != 'win32':
        import uvloop
        uvloop.install()
        logger.info("[AiProxy2Api] 启用uvloop高性能事件循环")
    else:
        logger.info("[AiProxy2Api] Windows系统，使用默认asyncio事件循环")
except ImportError:
    logger.info("[AiProxy2Api] uvloop未安装，使用默认asyncio事件循环")

# 1. 创建MCP的FastAPI应用实例
mcp_app = mcp.http_app(stateless_http=True, transport="streamable-http")

# 2. 定义应用生命周期
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    启动顺序:
    1. 初始化凭证存储
    2. 设置统一凭证管理器
    3. 启动MCP服务生命周期
    
    关闭顺序 (LIFO):
    1. 关闭MCP服务生命周期
    2. 关闭凭证存储
    """
    # --- 启动过程 ---
    # 1. 初始化凭证存储
    await storage_credential_manager.init()
    credential_storage = storage_credential_manager.get_storage()
    
    # 2. 设置统一凭证管理器的存储
    credential_manager.set_storage(credential_storage)
    setting.set_storage(credential_storage)
    
    # 2.1 初始化模型存储（如果凭证存储是 MySQL 类型）
    try:
        from app.core.credential_mysql import MysqlCredentialStorage
        if isinstance(credential_storage, MysqlCredentialStorage):
            model_storage = MySQLModelStorage(credential_storage._pool)
            model_storage_manager.set_storage(model_storage)
            logger.info("[AiProxy2Api] 模型存储初始化完成 (MySQL)")

            # 2.1.1 初始化供应商存储
            from app.services.provider.storage_mysql import init_provider_storage
            await init_provider_storage(credential_storage._pool)
            logger.info("[AiProxy2Api] 供应商存储初始化完成 (MySQL)")
    except Exception as e:
        logger.warning(f"[AiProxy2Api] 模型存储初始化失败: {e}")
    
    logger.info("[AiProxy2Api] 凭证存储初始化完成")

    # 2.2 初始化 API Key 服务
    await api_key_service.init()
    logger.info("[AiProxy2Api] API Key 服务初始化完成")
    
    # 3. 重新加载配置
    await setting.reload()
    logger.info("[AiProxy2Api] 核心服务初始化完成")
    
    # 4. 初始化代理池
    from app.core.proxy_pool import proxy_pool
    proxy_url = setting.grok_config.get("proxy_url", "")
    proxy_pool_url = setting.grok_config.get("proxy_pool_url", "")
    proxy_pool_interval = setting.grok_config.get("proxy_pool_interval", 300)
    proxy_pool.configure(proxy_url, proxy_pool_url, proxy_pool_interval)

    # 5. 验证 OAuth 配置
    # Requirements: 6.4 - 启动时验证 OAuth 配置
    validate_oauth_config()

    # 6. 初始化 Provider
    await init_providers()

    # 7. 管理MCP服务的生命周期
    mcp_lifespan_context = mcp_app.lifespan(app)
    await mcp_lifespan_context.__aenter__()
    logger.info("[MCP] MCP服务初始化完成")

    logger.info("[AiProxy2Api] 应用启动成功")
    
    try:
        yield
    finally:
        # --- 关闭过程 ---
        # 1. 退出MCP服务的生命周期
        await mcp_lifespan_context.__aexit__(None, None, None)
        logger.info("[MCP] MCP服务已关闭")
        
        # 2. 关闭凭证存储
        await storage_credential_manager.close()
        logger.info("[Credential] 凭证存储已关闭")

        # 3. 关闭 API Key 服务
        await api_key_service.close()
        logger.info("[ApiKeyService] API Key 服务已关闭")
        
        logger.info("[AiProxy2Api] 应用关闭成功")


# 初始化日志
logger.info("[AiProxy2Api] 应用正在启动...")

# 创建FastAPI应用
app = FastAPI(
    title="AiProxy2Api",
    description="Grok API 转换服务",
    version="1.3.1",
    lifespan=lifespan,
    docs_url="/api-docs",  # 把 Swagger UI 移到 /api-docs，避免和前端 /docs 冲突
    redoc_url="/api-redoc"
)

# 注册全局异常处理器
register_exception_handlers(app)

# 添加请求日志中间件
from starlette.middleware.base import BaseHTTPMiddleware
from fastapi import Request

class RequestLogMiddleware(BaseHTTPMiddleware):
    @staticmethod
    def _redact_json(value: Any, depth: int = 0) -> Any:
        if depth > 6:
            return "<truncated>"

        if isinstance(value, dict):
            redacted: dict[str, Any] = {}
            for k, v in value.items():
                key = str(k)
                key_l = key.lower()
                if (
                    key_l in {"authorization", "cookie", "set-cookie"}
                    or "token" in key_l
                    or "secret" in key_l
                    or "password" in key_l
                    or key_l.endswith("_key")
                    or key_l.endswith("_api_key")
                    or key_l == "api_key"
                ):
                    redacted[key] = "***"
                    continue

                if key_l == "messages" and isinstance(v, list):
                    # 默认不记录消息内容，只记录结构信息，避免泄露用户输入
                    log_msg_content = bool(
                        setting.global_config.get("log_request_message_content", False)
                    )
                    msgs = []
                    for m in v[:50]:
                        if not isinstance(m, dict):
                            msgs.append("<non-dict-message>")
                            continue
                        item: dict[str, Any] = {"role": m.get("role")}
                        content = m.get("content")
                        if log_msg_content:
                            item["content"] = RequestLogMiddleware._redact_json(
                                content, depth + 1
                            )
                        else:
                            if isinstance(content, str):
                                item["content"] = "<omitted>"
                                item["content_len"] = len(content)
                            elif isinstance(content, list):
                                item["content"] = "<omitted>"
                                item["content_items"] = len(content)
                            else:
                                item["content"] = "<omitted>" if content is not None else None
                        if "name" in m:
                            item["name"] = m.get("name")
                        if "tool_calls" in m and isinstance(m.get("tool_calls"), list):
                            item["tool_calls"] = len(m.get("tool_calls"))
                        msgs.append(item)
                    if len(v) > 50:
                        msgs.append({"_truncated": len(v) - 50})
                    redacted[key] = msgs
                    continue

                redacted[key] = RequestLogMiddleware._redact_json(v, depth + 1)
            return redacted

        if isinstance(value, list):
            if len(value) > 100:
                return [
                    *[RequestLogMiddleware._redact_json(x, depth + 1) for x in value[:100]],
                    {"_truncated": len(value) - 100},
                ]
            return [RequestLogMiddleware._redact_json(x, depth + 1) for x in value]

        if isinstance(value, str) and len(value) > 2000:
            return value[:2000] + "…"

        return value

    async def dispatch(self, request: Request, call_next):
        # 打印请求信息（避免泄露敏感信息）
        auth = request.headers.get("Authorization")
        if auth:
            scheme = auth.split(" ", 1)[0]
            auth_display = f"{scheme} ***"
        else:
            auth_display = "None"

        body_summary = None
        try:
            content_type = request.headers.get("content-type", "")
            if "application/json" in content_type.lower():
                body_bytes = await request.body()
                if body_bytes:
                    body_obj = orjson.loads(body_bytes)

                    # 常用字段摘要（INFO 级别默认只打摘要）
                    if isinstance(body_obj, dict):
                        msgs = body_obj.get("messages")
                        tools = body_obj.get("tools")
                        body_summary = {
                            "model": body_obj.get("model"),
                            "stream": body_obj.get("stream"),
                            "messages": len(msgs) if isinstance(msgs, list) else None,
                            "tools": len(tools) if isinstance(tools, list) else None,
                            "temperature": body_obj.get("temperature"),
                            "top_p": body_obj.get("top_p"),
                            "max_tokens": body_obj.get("max_tokens"),
                        }

                    # 需要时输出完整参数（会做脱敏）
                    if setting.global_config.get("log_request_body", False):
                        redacted = self._redact_json(body_obj)
                        max_len = int(setting.global_config.get("log_request_body_max_len", 8000))
                        dumped = orjson.dumps(redacted).decode("utf-8", errors="replace")
                        if len(dumped) > max_len:
                            dumped = dumped[:max_len] + "…"
                        logger.info(f"[请求体] {request.method} {request.url.path} | Body: {dumped}")
        except Exception as e:
            logger.debug(f"[请求体] 解析失败: {type(e).__name__}: {e}")

        body_summary_str = ""
        if body_summary is not None:
            try:
                body_summary_str = f" | BodySummary: {orjson.dumps(body_summary).decode('utf-8', errors='replace')}"
            except Exception:
                body_summary_str = ""

        logger.info(
            f"[请求] {request.method} {request.url.path} | Query: {dict(request.query_params)} | Headers: Authorization={auth_display}{body_summary_str}"
        )
        response = await call_next(request)
        logger.info(f"[响应] {request.method} {request.url.path} | Status: {response.status_code}")
        return response

app.add_middleware(RequestLogMiddleware)

# 添加 CORS 中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 注册路由
app.include_router(chat_router, prefix="/v1")
app.include_router(models_router, prefix="/v1")
app.include_router(images_router)
app.include_router(image_gen_router)  # 图片生成 API (/v1/images/generations)
app.include_router(admin_router)
app.include_router(usage_router)
app.include_router(providers_router)
app.include_router(models_admin_router)
app.include_router(apikeys_router, prefix="/api/admin") # Register under /api/admin/apikeys
app.include_router(providers_config_router, prefix="/api/admin") # Register under /api/admin/providers-config
app.include_router(cache_router, prefix="/api/admin")  # Gemini Context Cache 管理
app.include_router(oauth_router)  # OAuth 路由 (Requirements: 6.1, 6.2)

# Native Gemini Router
from app.api.gemini_routes import router as gemini_native_router
app.include_router(gemini_native_router)

# Vertex Gemini Native Router (with context caching support)
from app.api.vertex_gemini_routes import router as vertex_gemini_native_router
app.include_router(vertex_gemini_native_router)

# 挂载 Vue 前端静态文件
from fastapi.responses import FileResponse, HTMLResponse

vue_dist = Path("web/dist")
if vue_dist.exists():
    # 挂载静态资源
    app.mount("/assets", StaticFiles(directory="web/dist/assets"), name="vue-assets")
    
    # favicon
    @app.get("/favicon.png")
    async def favicon():
        return FileResponse("web/dist/favicon.png")

# SPA 路由处理 - 所有前端路由都返回 index.html
@app.get("/")
@app.get("/login")
@app.get("/credentials")
@app.get("/models")
@app.get("/settings")
@app.get("/chat")
@app.get("/usage")
@app.get("/tokens")
@app.get("/manage")
@app.get("/apikeys")
@app.get("/docs")
async def serve_spa():
    """Vue SPA 入口"""
    index_file = Path("web/dist/index.html")
    if index_file.exists():
        return FileResponse(index_file)
    return HTMLResponse("<h1>Frontend not built. Run: cd web && npm run build</h1>")


@app.get("/health")
async def health_check():
    """健康检查接口"""
    return {
        "status": "healthy",
        "service": "AiProxy2Api",
        "version": "1.0.3"
    }

# 挂载MCP服务器 
app.mount("", mcp_app)


if __name__ == "__main__":
    import uvicorn
    import os
    
    # 读取 worker 数量，默认为 1
    workers = int(os.getenv("WORKERS", "1"))
    
    # 提示多进程模式
    if workers > 1:
        logger.info(
            f"[AiProxy2Api] 多进程模式已启用 (workers={workers})。"
            f"建议使用 Redis/MySQL 存储以获得最佳性能。"
        )
    
    # 确定事件循环类型
    loop_type = "auto"
    if workers == 1 and sys.platform != 'win32':
        try:
            import uvloop
            loop_type = "uvloop"
        except ImportError:
            pass
    
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8001,
        workers=workers,
        loop=loop_type
    )
