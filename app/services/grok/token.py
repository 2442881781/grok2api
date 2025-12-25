"""
Grok Token 管理器 - 基于通用 TokenManager 的 Grok 特定实现

保持向后兼容性，同时使用新的多 Provider Token 管理架构。
"""

import time
import asyncio
from typing import Dict, Any, Optional, Tuple
from curl_cffi.requests import AsyncSession

from app.models.grok_models import TokenType, Models
from app.core.exception import GrokApiException
from app.core.logger import logger
from app.core.config import setting
from app.services.grok.statsig import get_dynamic_headers
from app.services.token.manager import (
    TokenManager, 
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

# Token 类型映射
TOKEN_TYPE_MAP = {
    TokenType.NORMAL: GenericTokenType.SSO_NORMAL,
    TokenType.SUPER: GenericTokenType.SSO_SUPER,
}


class GrokTokenManager:
    """
    Grok Token 管理器 - 封装通用 TokenManager 的 Grok 特定逻辑
    
    保持与旧 API 的兼容性，同时使用新的多 Provider 架构。
    """
    
    _instance: Optional['GrokTokenManager'] = None
    _lock = asyncio.Lock()

    def __new__(cls) -> 'GrokTokenManager':
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if hasattr(self, '_initialized'):
            return
        
        self._token_manager = TokenManager()
        self._initialized = True
        logger.debug("[GrokToken] 初始化完成")

    @property
    def token_data(self) -> Dict[str, Any]:
        """获取 Grok Token 数据（兼容旧 API）"""
        if self._token_manager.token_data is None:
            return {TokenType.NORMAL.value: {}, TokenType.SUPER.value: {}}
        
        grok_data = self._token_manager.token_data.get("grok", {})
        return {
            TokenType.NORMAL.value: grok_data.get(GenericTokenType.SSO_NORMAL.value, {}),
            TokenType.SUPER.value: grok_data.get(GenericTokenType.SSO_SUPER.value, {}),
        }

    @property
    def token_file(self):
        """获取 Token 文件路径"""
        return self._token_manager.token_file

    def set_storage(self, storage) -> None:
        """设置存储实例"""
        self._token_manager.set_storage(storage)

    async def _load_data(self) -> None:
        """加载数据"""
        await self._token_manager._load_data()

    async def _save_data(self) -> None:
        """保存数据"""
        await self._token_manager._save_data()

    def _mark_dirty(self) -> None:
        """标记数据需要保存"""
        self._token_manager._mark_dirty()

    async def start_batch_save(self) -> None:
        """启动批量保存任务"""
        await self._token_manager.start_batch_save()

    async def shutdown(self) -> None:
        """关闭"""
        await self._token_manager.shutdown()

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

    async def add_token(self, tokens: list[str], token_type: TokenType) -> None:
        """添加 Token"""
        if not tokens:
            return
        
        generic_type = TOKEN_TYPE_MAP.get(token_type, GenericTokenType.SSO_NORMAL)
        count = await self._token_manager.add_token("grok", generic_type, tokens)
        
        # 为 Grok Token 添加特定字段
        grok_data = self._token_manager.token_data.get("grok", {})
        type_data = grok_data.get(generic_type.value, {})
        
        for token in tokens:
            token = token.strip()
            if token and token in type_data:
                type_data[token]["remainingQueries"] = -1
                type_data[token]["heavyremainingQueries"] = -1
        
        self._mark_dirty()
        logger.info(f"[GrokToken] 添加 {count} 个 {token_type.value} Token")

    async def delete_token(self, tokens: list[str], token_type: TokenType) -> None:
        """删除 Token"""
        if not tokens:
            return
        
        generic_type = TOKEN_TYPE_MAP.get(token_type, GenericTokenType.SSO_NORMAL)
        count = await self._token_manager.delete_token("grok", generic_type, tokens)
        logger.info(f"[GrokToken] 删除 {count} 个 {token_type.value} Token")

    async def update_token_tags(
        self, token: str, token_type: TokenType, tags: list[str]
    ) -> None:
        """更新 Token 标签"""
        generic_type = TOKEN_TYPE_MAP.get(token_type, GenericTokenType.SSO_NORMAL)
        await self._token_manager.update_token_tags("grok", generic_type, token, tags)

    async def update_token_note(
        self, token: str, token_type: TokenType, note: str
    ) -> None:
        """更新 Token 备注"""
        generic_type = TOKEN_TYPE_MAP.get(token_type, GenericTokenType.SSO_NORMAL)
        await self._token_manager.update_token_note("grok", generic_type, token, note)

    async def update_token_value(
        self, old_token: str, new_token: str, token_type: TokenType
    ) -> None:
        """更新 Token 值"""
        generic_type = TOKEN_TYPE_MAP.get(token_type, GenericTokenType.SSO_NORMAL)
        await self._token_manager.update_token_value("grok", generic_type, old_token, new_token)

    def get_tokens(self) -> Dict[str, Any]:
        """获取所有 Token"""
        return self.token_data.copy()

    def _reload_if_needed(self) -> None:
        """重新加载数据"""
        self._token_manager._reload_if_needed()

    def get_token(self, model: str) -> str:
        """获取 Token"""
        jwt = self.select_token(model)
        return f"sso-rw={jwt};sso={jwt}"

    def select_token(self, model: str) -> str:
        """选择最优 Token（多进程安全）"""
        self._reload_if_needed()
        
        def select_best(
            tokens: Dict[str, Any], field: str
        ) -> Tuple[Optional[str], Optional[int]]:
            """选择最佳 Token"""
            unused, used = [], []

            for key, data in tokens.items():
                if data.get("status") == "expired":
                    continue
                
                if data.get("failedCount", 0) >= MAX_FAILURES:
                    continue

                remaining = int(data.get(field, -1))
                if remaining == 0:
                    continue

                if remaining == -1:
                    unused.append(key)
                elif remaining > 0:
                    used.append((key, remaining))

            if unused:
                return unused[0], -1
            if used:
                used.sort(key=lambda x: x[1], reverse=True)
                return used[0][0], used[0][1]
            return None, None

        snapshot = {
            TokenType.NORMAL.value: self.token_data[TokenType.NORMAL.value].copy(),
            TokenType.SUPER.value: self.token_data[TokenType.SUPER.value].copy()
        }

        if model == "grok-4-heavy":
            field = "heavyremainingQueries"
            token_key, remaining = select_best(snapshot[TokenType.SUPER.value], field)
        else:
            field = "remainingQueries"
            token_key, remaining = select_best(snapshot[TokenType.NORMAL.value], field)
            if token_key is None:
                token_key, remaining = select_best(
                    snapshot[TokenType.SUPER.value], field
                )

        if token_key is None:
            raise GrokApiException(
                f"没有可用 Token: {model}",
                "NO_AVAILABLE_TOKEN",
                {
                    "model": model,
                    "normal": len(snapshot[TokenType.NORMAL.value]),
                    "super": len(snapshot[TokenType.SUPER.value])
                }
            )

        status = "未使用" if remaining == -1 else f"剩余{remaining}次"
        logger.debug(f"[GrokToken] 分配 Token: {model} ({status})")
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
            for token_type in [TokenType.NORMAL.value, TokenType.SUPER.value]:
                if sso in self.token_data[token_type]:
                    grok_data = self._token_manager.token_data.get("grok", {})
                    generic_type = (
                        GenericTokenType.SSO_NORMAL.value 
                        if token_type == TokenType.NORMAL.value 
                        else GenericTokenType.SSO_SUPER.value
                    )
                    
                    if generic_type in grok_data and sso in grok_data[generic_type]:
                        if normal is not None:
                            grok_data[generic_type][sso]["remainingQueries"] = normal
                        if heavy is not None:
                            grok_data[generic_type][sso]["heavyremainingQueries"] = heavy
                        self._mark_dirty()
                        logger.info(f"[GrokToken] 更新限制: {sso[:10]}...")
                        return
            logger.warning(f"[GrokToken] 未找到: {sso[:10]}...")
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

            await self._token_manager.record_failure("grok", sso, status, msg)

        except Exception as e:
            logger.error(f"[GrokToken] 记录失败错误: {e}")

    async def reset_failure(self, auth_token: str) -> None:
        """重置失败计数"""
        try:
            sso = self._extract_sso(auth_token)
            if not sso:
                return

            await self._token_manager.reset_failure("grok", sso)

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
