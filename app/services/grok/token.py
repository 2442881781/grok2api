"""
Grok Token 管理器 - Grok 特定的业务逻辑

基于统一的 CredentialManager，添加 Grok 特定功能：
- Token 选择策略
- 限流检查
- Statsig 集成
"""

import asyncio
from typing import Dict, Any, Optional, Tuple
from curl_cffi.requests import AsyncSession

from app.models.grok_models import TokenType, Models
from app.core.exception import GrokApiException
from app.core.logger import logger
from app.core.config import setting
from app.services.grok.statsig import get_dynamic_headers
from app.services.token.manager_v2 import (
    credential_manager,
    TokenType as GenericTokenType,
    TokenStatus,
    MAX_FAILURES
)


# 常量
RATE_LIMIT_API = "https://grok.com/rest/rate-limits"
TIMEOUT = 30
BROWSER = "chrome133a"
TOKEN_INVALID = 401
STATSIG_INVALID = 403

# Token 类型映射: Grok 类型 -> 通用类型
TOKEN_TYPE_MAP = {
    TokenType.NORMAL: GenericTokenType.SSO_NORMAL,
    TokenType.SUPER: GenericTokenType.SSO_SUPER,
}


class GrokTokenManager:
    """
    Grok Token 管理器
    
    封装 Grok 特定的业务逻辑，底层使用统一的 CredentialManager。
    """
    
    _instance: Optional['GrokTokenManager'] = None

    def __new__(cls) -> 'GrokTokenManager':
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if hasattr(self, '_initialized'):
            return
        
        self._initialized = True
        self._rate_limits_unsupported_logged = False
        logger.debug("[GrokToken] 初始化完成")

    @property
    def token_data(self) -> Dict[str, Any]:
        """获取 Grok Token 数据"""
        data = credential_manager.get_tokens_by_provider_sync("grok")
        return {
            TokenType.NORMAL.value: data.get(GenericTokenType.SSO_NORMAL.value, {}),
            TokenType.SUPER.value: data.get(GenericTokenType.SSO_SUPER.value, {}),
        }

    @staticmethod
    def _extract_sso(auth_token: str) -> Optional[str]:
        """提取 SSO 值"""
        if "sso=" in auth_token:
            return auth_token.split("sso=")[1].split(";")[0]
        logger.warning("[GrokToken] 无法提取 SSO 值")
        return None

    def _find_token(self, sso: str) -> Tuple[Optional[str], Optional[Dict]]:
        """查找 Token"""
        for token_type in [TokenType.NORMAL.value, TokenType.SUPER.value]:
            if sso in self.token_data[token_type]:
                return token_type, self.token_data[token_type][sso]
        return None, None

    # ==================== CRUD 方法（委托给 CredentialManager）====================

    async def add_token(self, tokens: list[str], token_type: TokenType) -> None:
        """添加 Token"""
        if not tokens:
            return
        generic_type = TOKEN_TYPE_MAP.get(token_type, GenericTokenType.SSO_NORMAL)
        await credential_manager.add_token("grok", generic_type, tokens)

    async def delete_token(self, tokens: list[str], token_type: TokenType) -> None:
        """删除 Token"""
        if not tokens:
            return
        generic_type = TOKEN_TYPE_MAP.get(token_type, GenericTokenType.SSO_NORMAL)
        await credential_manager.delete_token("grok", generic_type, tokens)

    async def update_token_tags(
        self, token: str, token_type: TokenType, tags: list[str]
    ) -> None:
        """更新 Token 标签"""
        generic_type = TOKEN_TYPE_MAP.get(token_type, GenericTokenType.SSO_NORMAL)
        await credential_manager.update_token_tags("grok", generic_type, token, tags)

    async def update_token_note(
        self, token: str, token_type: TokenType, note: str
    ) -> None:
        """更新 Token 备注"""
        generic_type = TOKEN_TYPE_MAP.get(token_type, GenericTokenType.SSO_NORMAL)
        await credential_manager.update_token_note("grok", generic_type, token, note)

    async def update_token_account(
        self, token: str, token_type: TokenType, account: str
    ) -> None:
        """更新 Token 账号"""
        generic_type = TOKEN_TYPE_MAP.get(token_type, GenericTokenType.SSO_NORMAL)
        await credential_manager.update_token_account("grok", generic_type, token, account)

    async def update_token_value(
        self, old_token: str, new_token: str, token_type: TokenType
    ) -> None:
        """更新 Token 值"""
        generic_type = TOKEN_TYPE_MAP.get(token_type, GenericTokenType.SSO_NORMAL)
        await credential_manager.update_token_value("grok", generic_type, old_token, new_token)

    def get_tokens(self) -> Dict[str, Any]:
        """获取所有 Token"""
        return self.token_data.copy()

    # ==================== Grok 特定方法 ====================

    async def get_token_async(self, model: str) -> str:
        """获取 Token（格式化为 Cookie）- 异步版本"""
        jwt = await self.select_token_async(model)
        return f"sso-rw={jwt};sso={jwt}"

    def get_token(self, model: str) -> str:
        """获取 Token（格式化为 Cookie）- 同步版本（仅用于文件存储）"""
        jwt = self.select_token(model)
        return f"sso-rw={jwt};sso={jwt}"

    async def select_token_async(self, model: str) -> str:
        """
        选择最优 Token（使用 Round Robin 负载均衡）- 异步版本
        
        优先选择剩余查询次数多的 Token，同时使用 Round Robin 均匀分配请求。
        """
        # 异步获取 token 数据
        data = await credential_manager.get_tokens_by_provider("grok")
        token_data = {
            TokenType.NORMAL.value: data.get(GenericTokenType.SSO_NORMAL.value, {}),
            TokenType.SUPER.value: data.get(GenericTokenType.SSO_SUPER.value, {}),
        }
        
        return self._select_token_from_data(model, token_data)

    def select_token(self, model: str) -> str:
        """
        选择最优 Token（使用 Round Robin 负载均衡）- 同步版本（仅用于文件存储）
        """
        return self._select_token_from_data(model, self.token_data)

    def _select_token_from_data(self, model: str, token_data: Dict[str, Any]) -> str:
        """
        从给定的 token 数据中选择最优 Token
        """
        def get_available_tokens(
            tokens: Dict[str, Any], field: str
        ) -> list[Tuple[str, int]]:
            """获取所有可用 Token 及其剩余次数"""
            available = []

            for key, data in tokens.items():
                if data.get("status") == "expired":
                    continue
                
                if data.get("failedCount", 0) >= MAX_FAILURES:
                    continue

                remaining = int(data.get(field, -1))
                if remaining == 0:
                    continue

                # -1 表示未使用，视为无限次数
                available.append((key, remaining if remaining > 0 else 999999))

            return available

        snapshot = {
            TokenType.NORMAL.value: token_data.get(TokenType.NORMAL.value, {}).copy(),
            TokenType.SUPER.value: token_data.get(TokenType.SUPER.value, {}).copy()
        }

        if model == "grok-4-heavy":
            field = "heavyremainingQueries"
            available = get_available_tokens(snapshot[TokenType.SUPER.value], field)
        else:
            field = "remainingQueries"
            available = get_available_tokens(snapshot[TokenType.NORMAL.value], field)
            if not available:
                available = get_available_tokens(snapshot[TokenType.SUPER.value], field)

        if not available:
            raise GrokApiException(
                f"没有可用 Token: {model}",
                "NO_AVAILABLE_TOKEN",
                {
                    "model": model,
                    "normal": len(snapshot[TokenType.NORMAL.value]),
                    "super": len(snapshot[TokenType.SUPER.value])
                }
            )

        # 使用 Round Robin 从可用 Token 中选择
        index = credential_manager._round_robin_index.get("grok", 0) % len(available)
        credential_manager._round_robin_index["grok"] = (index + 1) % len(available)
        
        token_key, remaining = available[index]
        status = "未使用" if remaining >= 999999 else f"剩余{remaining}次"
        logger.debug(f"[GrokToken] Round Robin 分配 Token [{index + 1}/{len(available)}]: {model} ({status})")
        return token_key

    async def check_limits(
        self, auth_token: str, model: str
    ) -> Optional[Dict[str, Any]]:
        """检查速率限制"""
        try:
            rate_model = Models.to_rate_limit(model)
            payload = {"requestKind": "DEFAULT", "modelName": rate_model}
            
            cf = setting.grok_config.get("cf_clearance", "")
            headers = get_dynamic_headers("/rest/rate-limits")
            headers["Cookie"] = f"{auth_token};{cf}" if cf else auth_token

            retry_codes = setting.grok_config.get("retry_status_codes", [401, 429])
            MAX_OUTER_RETRY = 3
            
            for outer_retry in range(MAX_OUTER_RETRY + 1):
                max_403_retries = 5
                retry_403_count = 0
                
                while retry_403_count <= max_403_retries:
                    from app.core.proxy_pool import proxy_pool
                    
                    if retry_403_count > 0 and proxy_pool._enabled:
                        logger.info(
                            f"[GrokToken] 403重试 {retry_403_count}/{max_403_retries}，刷新代理..."
                        )
                        proxy = await proxy_pool.force_refresh()
                    else:
                        proxy = await setting.get_proxy_async("service")
                    
                    proxies = {"http": proxy, "https": proxy} if proxy else None
                    
                    async with AsyncSession() as session:
                        response = await session.post(
                            RATE_LIMIT_API,
                            headers=headers,
                            json=payload,
                            impersonate=BROWSER,
                            timeout=TIMEOUT,
                            proxies=proxies
                        )

                        if response.status_code == 403 and proxy_pool._enabled:
                            retry_403_count += 1
                            
                            if retry_403_count <= max_403_retries:
                                logger.warning(
                                    f"[GrokToken] 遇到403错误，正在重试 "
                                    f"({retry_403_count}/{max_403_retries})..."
                                )
                                await asyncio.sleep(0.5)
                                continue
                            
                            logger.error(
                                f"[GrokToken] 403错误，已重试{retry_403_count-1}次，放弃"
                            )
                            sso = self._extract_sso(auth_token)
                            if sso:
                                await self.record_failure(
                                    auth_token, 403, "服务器被Block"
                                )
                        
                        if response.status_code in retry_codes:
                            if outer_retry < MAX_OUTER_RETRY:
                                delay = (outer_retry + 1) * 0.1
                                logger.warning(
                                    f"[GrokToken] 遇到{response.status_code}错误，"
                                    f"外层重试 ({outer_retry+1}/{MAX_OUTER_RETRY})，"
                                    f"等待{delay}s..."
                                )
                                await asyncio.sleep(delay)
                                break
                            else:
                                logger.error(
                                    f"[GrokToken] {response.status_code}错误，"
                                    f"已重试{outer_retry}次，放弃"
                                )
                                sso = self._extract_sso(auth_token)
                                if sso:
                                    if response.status_code == 401:
                                        await self.record_failure(
                                            auth_token, 401, "Token失效"
                                        )
                                    else:
                                        await self.record_failure(
                                            auth_token, 
                                            response.status_code, 
                                            f"错误: {response.status_code}"
                                        )
                                return None

                        if response.status_code == 200:
                            data = response.json()
                            sso = self._extract_sso(auth_token)
                            
                            if outer_retry > 0 or retry_403_count > 0:
                                logger.info(f"[GrokToken] 重试成功！")
                            
                            if sso:
                                if model == "grok-4-heavy":
                                    await self.update_limits(
                                        sso, 
                                        normal=None, 
                                        heavy=data.get("remainingQueries", -1)
                                    )
                                    logger.info(
                                        f"[GrokToken] 更新限制: {sso[:10]}..., "
                                        f"heavy={data.get('remainingQueries', -1)}"
                                    )
                                else:
                                    await self.update_limits(
                                        sso, 
                                        normal=data.get("remainingTokens", -1), 
                                        heavy=None
                                    )
                                    logger.info(
                                        f"[GrokToken] 更新限制: {sso[:10]}..., "
                                        f"basic={data.get('remainingTokens', -1)}"
                                    )
                            
                            return data
                        elif response.status_code in (404, 405):
                            # 速率限制接口并非稳定公开接口，可能随 Grok 变更而返回 404/405。
                            # 该接口不可用不应影响正常对话，也不应计入 Token 失败次数。
                            if not self._rate_limits_unsupported_logged:
                                logger.info(
                                    f"[GrokToken] 速率限制接口不可用(status:{response.status_code})，跳过限制更新"
                                )
                                self._rate_limits_unsupported_logged = True
                            return {"unsupported": True, "status": response.status_code}
                        else:
                            logger.warning(
                                f"[GrokToken] 获取限制失败: {response.status_code}"
                            )
                            sso = self._extract_sso(auth_token)
                            if sso:
                                await self.record_failure(
                                    auth_token, 
                                    response.status_code, 
                                    f"错误: {response.status_code}"
                                )
                            return None

        except Exception as e:
            logger.error(f"[GrokToken] 检查限制错误: {e}")
            return None

    async def update_limits(
        self, sso: str, normal: Optional[int] = None, heavy: Optional[int] = None
    ) -> None:
        """更新限制"""
        try:
            storage = credential_manager._ensure_storage()
            
            # 查找 token 类型
            token_type, _ = self._find_token(sso)
            if not token_type:
                logger.warning(f"[GrokToken] 未找到: {sso[:10]}...")
                return
            
            # 映射到通用类型
            generic_type = (
                GenericTokenType.SSO_NORMAL.value 
                if token_type == TokenType.NORMAL.value 
                else GenericTokenType.SSO_SUPER.value
            )
            
            # 更新查询次数
            remaining = normal if normal is not None else -1
            heavy_remaining = heavy if heavy is not None else -1
            await storage.update_queries("grok", generic_type, sso, remaining, heavy_remaining)
            
            logger.info(f"[GrokToken] 更新限制: {sso[:10]}...")
        except Exception as e:
            logger.error(f"[GrokToken] 更新限制错误: {e}")

    async def record_failure(self, auth_token: str, status: int, msg: str) -> None:
        """记录失败"""
        try:
            if status == STATSIG_INVALID:
                logger.warning(
                    "[GrokToken] IP被Block，请: 1.更换IP 2.使用代理 3.配置CF值"
                )
                return

            sso = self._extract_sso(auth_token)
            if not sso:
                return

            await credential_manager.record_failure("grok", sso, status, msg)

        except Exception as e:
            logger.error(f"[GrokToken] 记录失败错误: {e}")

    async def reset_failure(self, auth_token: str) -> None:
        """重置失败计数"""
        try:
            sso = self._extract_sso(auth_token)
            if not sso:
                return

            await credential_manager.reset_failure("grok", sso)

        except Exception as e:
            logger.error(f"[GrokToken] 重置失败错误: {e}")

    async def validate_token(self, token: str) -> bool:
        """验证 Grok Token"""
        try:
            auth_token = f"sso-rw={token};sso={token}"
            result = await self.check_limits(auth_token, "grok-3")
            return result is not None
        except Exception:
            return False


# 全局实例
token_manager = GrokTokenManager()
