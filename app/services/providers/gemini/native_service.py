from typing import Dict, Any, AsyncGenerator, Optional, List, Union
import json
import aiohttp
from fastapi.responses import StreamingResponse, JSONResponse

from app.core.logger import logger
from app.core.exception import ProviderException, ProviderErrorCode
from app.services.token.manager_v2 import credential_manager, TokenType
from app.services.usage import get_usage_service


class NativeGeminiService:
    """
    Direct HTTP Proxy for Google Gemini API.
    Forwards requests directly to Google's REST API, managing API keys only.
    Removes local SDK wrapping and server-side tool execution.
    """

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

    async def _record_usage(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        request_id: Optional[str] = None
    ) -> None:
        """记录用量数据"""
        try:
            usage_service = await get_usage_service()
            await usage_service.record_usage(
                model=f"gemini/{model}",
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                request_id=request_id,
            )
        except Exception as e:
            logger.warning(f"[NativeGemini] 记录用量失败: {e}")

    async def _get_api_key(self, allowed_credentials: Optional[List[str]] = None) -> str:
        """Get a valid API key from the credential manager."""
        try:
            # We don't need get_tokens_by_provider anymore, select_credential handles it
            
            credential = await credential_manager.select_credential_round_robin(
                "gemini", 
                allowed_list=allowed_credentials
            )
            
            if credential and credential.credential_type == TokenType.KEYS.value:
                logger.info(f"[NativeGemini] Using credential: {credential.credential_key[:10]}...")
                return credential.credential_key
            
            # Fallback logic is problematic with allowed_credentials. 
            # If select_credential returns None with a filter, we should NOT fallback to random keys.
            if allowed_credentials:
                 raise Exception("No active Gemini API key found in allowed list")

            # Fallback to old behavior (get any active key manually) only if no filters
            tokens = await credential_manager.get_tokens_by_provider("gemini")
            api_keys = tokens.get(TokenType.KEYS.value, {})
            for key, data in api_keys.items():
                if data.get("status") == "active":
                    logger.info(f"[NativeGemini] Using credential (fallback): {key[:10]}...")
                    return key
            
            raise Exception("No active Gemini API key found")
            
        except Exception as e:
            logger.error(f"[NativeGemini] Failed to get API key: {e}")
            raise ProviderException(
                message=f"No available Gemini API key: {str(e)}",
                error_code=ProviderErrorCode.AUTH_FAILED,
                provider="gemini_native"
            )

    async def proxy_request(
        self, 
        method: str, 
        url_suffix: str, 
        payload: Optional[Dict] = None,
        stream: bool = False,
        headers: Optional[Dict] = None,
        allowed_credentials: Optional[List[str]] = None
    ):
        """
        Forward request to Google API.
        
        Args:
            method: HTTP method (POST, GET, etc.)
            url_suffix: API path after base URL (e.g. 'models/gemini-pro:generateContent')
            payload: JSON body
            headers: HTTP Headers
            stream: Whether to stream the response
            allowed_credentials: Optional list of credential keys to restrict usage to.
        """
        # Get API Key
        api_key = await self._get_api_key(allowed_credentials)
        
        target_url = f"{self.BASE_URL}/{url_suffix}"
        
        # Inject API Key
        final_params = {"key": api_key} # Start with key, then add other params if needed
        
        # Default headers
        final_headers = headers.copy() if headers else {}
        final_headers["Content-Type"] = "application/json"
        
        timeout = aiohttp.ClientTimeout(total=300) # 5 minutes timeout for long generations

        async def _stream_generator(response, model_name):
            total_prompt_tokens = 0
            total_completion_tokens = 0
            buffer = ""
            content_parts = []  # 收集 AI 响应内容
            try:
                async for chunk in response.content.iter_any():
                    # 尝试从流中提取用量信息 (Gemini 原生流通常包含 usageMetadata)
                    chunk_str = chunk.decode('utf-8', errors='ignore')
                    buffer += chunk_str

                    # 尝试提取 AI 响应内容
                    try:
                        # Gemini 流格式可能是 JSON 对象数组
                        import re
                        text_matches = re.findall(r'"text":\s*"([^"]*(?:\\.[^"]*)*)"', chunk_str)
                        for text in text_matches:
                            # 处理转义字符
                            decoded_text = text.encode().decode('unicode_escape')
                            content_parts.append(decoded_text)
                    except:
                        pass

                    yield chunk

                # 在流结束后，尝试从 buffer 中提取最终用量
                # Google 的流格式通常是 [ {...}, {...} ]
                # 这种简单的字符串查找可能不够健壮，但对于统计来说是一个开始
                import re
                prompt_matches = re.findall(r'"promptTokenCount":\s*(\d+)', buffer)
                completion_matches = re.findall(r'"candidatesTokenCount":\s*(\d+)', buffer)

                if prompt_matches: total_prompt_tokens = int(prompt_matches[-1])
                if completion_matches: total_completion_tokens = int(completion_matches[-1])

                if total_prompt_tokens > 0 or total_completion_tokens > 0:
                    import uuid
                    await self._record_usage(
                        model=model_name,
                        prompt_tokens=total_prompt_tokens,
                        completion_tokens=total_completion_tokens,
                        request_id=f"gemini-native-stream-{str(uuid.uuid4())[:8]}"
                    )

                # 记录完整 AI 响应
                if content_parts:
                    complete_response = "".join(content_parts)
                    logger.info(f"[AI Response] model=gemini/{model_name}\n{complete_response}")

            except Exception as e:
                logger.error(f"[NativeGemini] Stream forward error: {e}")
                raise e
            finally:
                response.close()

        try:
            # We use a new session for each request to avoid connection pool issues with changing keys/proxies
            # In high load, we might want to share session, but for now this is safer.
            async with aiohttp.ClientSession(timeout=timeout) as session:
                req_args = {
                    "method": method,
                    "url": target_url,
                    "params": final_params,
                    "headers": final_headers,
                }
                if payload:
                    req_args["json"] = payload

                logger.info(f"[NativeGemini] Proxying {method} to {target_url}")
                
                # If streaming, we return the generator immediately
                if stream:
                    response = await session.request(**req_args)
                    if response.status >= 400:
                        error_text = await response.text()
                        logger.error(f"[NativeGemini] Upstream error ({response.status}): {error_text}")
                        return JSONResponse(
                            status_code=response.status, 
                            content=json.loads(error_text) if error_text.startswith('{') else {"error": error_text}
                        )
                    
                    # Direct stream forwarding
                    model_name = url_suffix.split(':')[0].split('/')[-1] if ':' in url_suffix else "unknown"
                    return StreamingResponse(
                        _stream_generator(response, model_name),
                        status_code=response.status,
                        media_type=response.headers.get("Content-Type", "application/json")
                    )
                
                # Non-streaming
                async with session.request(**req_args) as response:
                    content = await response.json()

                    if response.status >= 400:
                        logger.error(f"[NativeGemini] Upstream error ({response.status}): {content}")
                        # Return the error from Google directly
                        return JSONResponse(status_code=response.status, content=content)

                    # 记录用量
                    usage = content.get("usageMetadata", {})
                    model_name = url_suffix.split(':')[0].split('/')[-1] if ':' in url_suffix else "unknown"
                    if usage:
                        import uuid
                        await self._record_usage(
                            model=model_name,
                            prompt_tokens=usage.get("promptTokenCount", 0),
                            completion_tokens=usage.get("candidatesTokenCount", 0),
                            request_id=f"gemini-native-{str(uuid.uuid4())[:8]}"
                        )

                    # 记录 AI 响应内容
                    try:
                        candidates = content.get("candidates", [])
                        if candidates:
                            parts = candidates[0].get("content", {}).get("parts", [])
                            response_texts = []
                            for part in parts:
                                text = part.get("text", "")
                                if text:
                                    response_texts.append(text)
                            if response_texts:
                                complete_response = "".join(response_texts)
                                logger.info(f"[AI Response] model=gemini/{model_name}\n{complete_response}")
                    except Exception as e:
                        logger.warning(f"[AI Response] 解析 Gemini 响应失败: {e}")

                    return content

        except Exception as e:
            logger.error(f"[NativeGemini] Proxy request failed: {e}")
            raise ProviderException(
                message=f"Proxy error: {str(e)}",
                error_code=ProviderErrorCode.NETWORK_ERROR,
                provider="gemini_native"
            )

    # --- Specific Proxy Methods ---

    async def generate_content(
        self, 
        model: str, 
        payload: Dict,
        stream: bool = False,
        allowed_credentials: Optional[List[str]] = None
    ):
        """Proxy generateContent."""
        action = "streamGenerateContent" if stream else "generateContent"
        # If it's a stream request, Google supports alt=sse for Server-Sent Events if requested
        # But by default streamGenerateContent returns a JSON array stream.
        # We will let the upstream decide based on params or default.
        
        # Ensure model has 'models/' prefix if missing (though route usually provides it or clean it)
        # Google API expects 'models/gemini-pro:generateContent'
        # But 'model' arg coming in might be just 'gemini-pro'
        
        clean_model = model
        if "models/" in clean_model:
            clean_model = clean_model.split("/")[-1]
            
        path = f"models/{clean_model}:{action}"
        
        return await self.proxy_request(
            method="POST",
            url_suffix=path,
            payload=payload,
            stream=stream,
            allowed_credentials=allowed_credentials
        )

    async def embed_content(
        self, 
        model: str, 
        payload: Dict,
        allowed_credentials: Optional[List[str]] = None
    ):
        """Proxy embedContent."""
        clean_model = model
        if "models/" in clean_model:
            clean_model = clean_model.split("/")[-1]
            
        path = f"models/{clean_model}:embedContent"
        return await self.proxy_request(
            "POST", 
            path, 
            payload=payload,
            allowed_credentials=allowed_credentials
        )

    # Legacy image/interaction methods can also be proxied if endpoints match
    # For now, we implement the ones requested. 
    
    # Image Generation (Imagen) -> 'models/imagen-3.0-generate-002:predict' or similar?
    # Actually Google AI Studio uses generateContent? No, Vertex uses predict.
    # The previous code used client.models.generate_images.
    # The REST equivalent is https://generativelanguage.googleapis.com/v1beta/models/imagen-3.0-generate-002:predict ?
    # Or keep it unimplemented if user only cares about text/multimodal chat for now.
    # The user said "Like Gemini native format... direct forward". 
    # Let's clean up the class and leave the main proxy wrapper.


native_gemini_service = NativeGeminiService()
