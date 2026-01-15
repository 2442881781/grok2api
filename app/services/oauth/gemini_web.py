# app/services/oauth/gemini_web.py
"""
Gemini Web OAuth 服务

实现基于 Cookie 的 Gemini Web 凭证管理。
用户从浏览器复制 Cookie，系统从 Gemini 页面获取 SNlM0e token 和 PUSH_ID。

支持两种独立的凭证类型：
- oauth-web-b: 商业版 (business.gemini.google)
- oauth-web-c: 消费者版 (gemini.google.com)

参考: gemininixiang 项目实现
"""

import re
import time
import httpx
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Literal
from enum import Enum

from app.core.logger import logger


class GeminiWebVersion(str, Enum):
    """Gemini Web 版本"""
    BUSINESS = "business"  # 商业版 oauth-web-b
    CONSUMER = "consumer"  # 消费者版 oauth-web-c


# 版本对应的 URL
GEMINI_VERSION_URLS = {
    GeminiWebVersion.BUSINESS: "https://business.gemini.google",
    GeminiWebVersion.CONSUMER: "https://gemini.google.com",
}

# 凭证类型对应的版本
CREDENTIAL_TYPE_VERSION_MAP = {
    "oauth-web-b": GeminiWebVersion.BUSINESS,
    "oauth-web-c": GeminiWebVersion.CONSUMER,
    "oauth-web": GeminiWebVersion.CONSUMER,  # 向后兼容，默认消费者版
}


class GeminiWebOAuthException(Exception):
    """Gemini Web OAuth 异常"""

    def __init__(self, message: str, error_code: str = "GEMINI_WEB_ERROR", details: Optional[Dict] = None):
        self.message = message
        self.error_code = error_code
        self.details = details or {}
        super().__init__(message)


# Cookie 字段映射 (浏览器 cookie 名 -> 配置字段名)
# 支持 __Secure-1PSID 和 __Secure-3PSID 两种格式
COOKIE_FIELD_MAP = {
    # 1PSID 系列 (旧版)
    "__Secure-1PSID": "SECURE_1PSID",
    "__Secure-1PSIDTS": "SECURE_1PSIDTS",
    "__Secure-1PAPISID": "SAPISID",
    "__Secure-1PSIDCC": "SECURE_1PSIDCC",
    # 3PSID 系列 (新版)
    "__Secure-3PSID": "SECURE_1PSID",  # 映射到同一字段
    "__Secure-3PSIDTS": "SECURE_1PSIDTS",
    "__Secure-3PAPISID": "SAPISID",
    "__Secure-3PSIDCC": "SECURE_1PSIDCC",
    # 通用字段
    "SAPISID": "SAPISID",
    "SID": "SID",
    "HSID": "HSID",
    "SSID": "SSID",
    "APISID": "APISID",
    "NID": "NID",
}

# 默认模型 ID
DEFAULT_MODEL_IDS = {
    "flash": "56fdd199312815e2",
    "pro": "e6fa609c3fa255c0",
    "thinking": "e051ce1aa80aa576",
}


@dataclass
class GeminiWebCredential:
    """
    Gemini Web 凭证信息
    """
    # Cookie 字段 (支持 1PSID 和 3PSID 系列)
    secure_1psid: str  # __Secure-1PSID 或 __Secure-3PSID
    secure_1psidts: str = ""  # __Secure-1PSIDTS 或 __Secure-3PSIDTS
    secure_1psidcc: str = ""  # __Secure-1PSIDCC 或 __Secure-3PSIDCC
    sapisid: str = ""
    sid: str = ""
    hsid: str = ""
    ssid: str = ""
    apisid: str = ""
    nid: str = ""  # NID cookie

    # Token 信息（从页面获取）
    snlm0e: str = ""  # AT Token
    push_id: str = ""  # 图片上传 ID

    # 完整 Cookie 字符串
    full_cookie: str = ""

    # Gemini URL（商业版或消费者版）
    gemini_url: str = ""
    
    # 版本类型
    version: GeminiWebVersion = GeminiWebVersion.CONSUMER

    # 模型信息
    models: List[str] = field(default_factory=list)
    model_ids: Dict[str, str] = field(default_factory=lambda: DEFAULT_MODEL_IDS.copy())

    # 元数据
    created_at: float = field(default_factory=time.time)
    email: Optional[str] = None

    def is_valid(self) -> bool:
        """检查凭证是否有效"""
        return bool(self.secure_1psid and self.snlm0e)

    def get_cookie_string(self) -> str:
        """获取完整的 Cookie 字符串"""
        if self.full_cookie:
            return self.full_cookie

        cookies = [f"__Secure-1PSID={self.secure_1psid}"]
        if self.secure_1psidts:
            cookies.append(f"__Secure-1PSIDTS={self.secure_1psidts}")
        if self.sapisid:
            cookies.append(f"SAPISID={self.sapisid}")
            cookies.append(f"__Secure-1PAPISID={self.sapisid}")
        if self.sid:
            cookies.append(f"SID={self.sid}")
        if self.hsid:
            cookies.append(f"HSID={self.hsid}")
        if self.ssid:
            cookies.append(f"SSID={self.ssid}")
        if self.apisid:
            cookies.append(f"APISID={self.apisid}")

        return "; ".join(cookies)

    def to_dict(self) -> Dict:
        """转换为字典"""
        return {
            "SECURE_1PSID": self.secure_1psid,
            "SECURE_1PSIDTS": self.secure_1psidts,
            "SECURE_1PSIDCC": self.secure_1psidcc,
            "SAPISID": self.sapisid,
            "SID": self.sid,
            "HSID": self.hsid,
            "SSID": self.ssid,
            "APISID": self.apisid,
            "NID": self.nid,
            "SNLM0E": self.snlm0e,
            "PUSH_ID": self.push_id,
            "FULL_COOKIE": self.full_cookie,
            "GEMINI_URL": self.gemini_url,
            "VERSION": self.version.value if isinstance(self.version, GeminiWebVersion) else self.version,
            "MODELS": self.models,
            "MODEL_IDS": self.model_ids,
            "created_at": self.created_at,
            "email": self.email,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "GeminiWebCredential":
        """从字典创建"""
        version_str = data.get("VERSION", "consumer")
        version = GeminiWebVersion(version_str) if version_str in [v.value for v in GeminiWebVersion] else GeminiWebVersion.CONSUMER
        
        return cls(
            secure_1psid=data.get("SECURE_1PSID", ""),
            secure_1psidts=data.get("SECURE_1PSIDTS", ""),
            secure_1psidcc=data.get("SECURE_1PSIDCC", ""),
            sapisid=data.get("SAPISID", ""),
            sid=data.get("SID", ""),
            hsid=data.get("HSID", ""),
            ssid=data.get("SSID", ""),
            apisid=data.get("APISID", ""),
            nid=data.get("NID", ""),
            snlm0e=data.get("SNLM0E", ""),
            push_id=data.get("PUSH_ID", ""),
            full_cookie=data.get("FULL_COOKIE", ""),
            gemini_url=data.get("GEMINI_URL", ""),
            version=version,
            models=data.get("MODELS", []),
            model_ids=data.get("MODEL_IDS", DEFAULT_MODEL_IDS.copy()),
            created_at=data.get("created_at", time.time()),
            email=data.get("email"),
        )


def mask_cookie(cookie: Optional[str], visible_chars: int = 6) -> str:
    """
    脱敏 Cookie 值

    Args:
        cookie: 原始 Cookie
        visible_chars: 前后可见字符数

    Returns:
        脱敏后的 Cookie
    """
    if cookie is None or cookie == "":
        return ""
    if len(cookie) <= visible_chars * 2:
        return "*" * len(cookie)
    return f"{cookie[:visible_chars]}...{cookie[-visible_chars:]}"


class GeminiWebOAuthService:
    """
    Gemini Web OAuth 服务

    实现基于 Cookie 的凭证管理：
    1. 解析用户提供的 Cookie 字符串
    2. 从 Gemini 页面获取 SNlM0e token 和 PUSH_ID
    3. 存储和管理凭证

    支持两种独立的 Gemini 版本：
    - 商业版 (oauth-web-b): https://business.gemini.google
    - 消费者版 (oauth-web-c): https://gemini.google.com
    """

    def __init__(self, version: GeminiWebVersion = GeminiWebVersion.CONSUMER):
        """
        初始化服务
        
        Args:
            version: Gemini 版本（商业版或消费者版）
        """
        self._version = version
        self._gemini_url = GEMINI_VERSION_URLS[version]
        self._http_client: Optional[httpx.AsyncClient] = None

    async def _get_http_client(self) -> httpx.AsyncClient:
        """获取 HTTP 客户端"""
        if self._http_client is None or self._http_client.is_closed:
            self._http_client = httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=True,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                }
            )
        return self._http_client

    async def close(self):
        """关闭 HTTP 客户端"""
        if self._http_client and not self._http_client.is_closed:
            await self._http_client.aclose()
            self._http_client = None

    def parse_cookie_string(self, cookie_str: str) -> Dict[str, str]:
        """
        解析完整 Cookie 字符串，提取所需字段

        Args:
            cookie_str: 完整的 Cookie 字符串

        Returns:
            解析后的字段字典
        """
        result = {}
        if not cookie_str:
            return result

        for item in cookie_str.split(";"):
            item = item.strip()
            if "=" in item:
                eq_index = item.index("=")
                key = item[:eq_index].strip()
                value = item[eq_index + 1:].strip()
                if key in COOKIE_FIELD_MAP:
                    result[COOKIE_FIELD_MAP[key]] = value

        return result

    def _get_cookie_domains(self, url: str) -> list:
        """
        根据 URL 获取需要设置的 Cookie 域名列表

        商业版 Gemini 需要同时设置 .google.com 和 .business.gemini.google 两个域名的 Cookie，
        因为认证通过 accounts.google.com 进行，但应用在 business.gemini.google 上。

        Args:
            url: Gemini URL

        Returns:
            Cookie 域名列表
        """
        if "business.gemini.google" in url:
            # 商业版需要两个域名：Google 账号认证 + 商业版应用
            return [".google.com", ".business.gemini.google"]
        else:
            return [".google.com"]

    async def fetch_tokens_from_page(self, cookies_str: str) -> Dict:
        """
        从 Gemini 页面获取 SNlM0e、PUSH_ID 和可用模型列表

        只访问当前版本对应的 URL。
        
        参考 gemininixiang 项目实现：使用 session.cookies.set() 逐个设置 Cookie

        Args:
            cookies_str: Cookie 字符串

        Returns:
            包含 snlm0e, push_id, models, model_ids, gemini_url, version 的字典
        """
        result = {
            "snlm0e": "", 
            "push_id": "", 
            "models": [], 
            "model_ids": {}, 
            "gemini_url": self._gemini_url,
            "version": self._version.value
        }

        try:
            url = self._gemini_url
            logger.debug(f"[GeminiWeb] 访问 {self._version.value} 版: {url}")

            # 获取代理配置
            proxy_url = None
            try:
                from app.core.config import setting
                proxy_url = await setting.get_proxy_async("service")
                if proxy_url:
                    logger.debug(f"[GeminiWeb] 使用代理: {proxy_url}")
            except Exception as e:
                logger.debug(f"[GeminiWeb] 获取代理配置失败: {e}")

            # 构建 httpx 客户端参数（参考 gemininixiang 项目）
            client_kwargs = {
                "timeout": 30.0,
                "follow_redirects": True,
                "headers": {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                }
            }
            
            # 添加代理配置
            if proxy_url:
                client_kwargs["proxy"] = proxy_url

            # 使用 session.cookies.set() 逐个设置 Cookie（参考 gemininixiang 项目）
            # 这种方式比直接在请求头中设置 Cookie 更可靠
            async with httpx.AsyncClient(**client_kwargs) as client:
                # 逐个设置 cookies 到 session
                for item in cookies_str.split(";"):
                    item = item.strip()
                    if "=" in item:
                        eq_index = item.index("=")
                        key = item[:eq_index].strip()
                        value = item[eq_index + 1:].strip()
                        client.cookies.set(key, value, domain=".google.com")
                
                resp = await client.get(url)
                if resp.status_code != 200:
                    logger.warning(f"[GeminiWeb] {url} 返回 HTTP {resp.status_code}")
                    return result
                
                html = resp.text
                logger.info(f"[GeminiWeb] 成功访问 {self._version.value} 版: {url}")

            # 调试：打印页面长度
            logger.debug(f"[GeminiWeb] 页面长度: {len(html)} 字符")

            # 检查是否被重定向到登录页面
            login_page_indicators = [
                'base href="https://auth.business.gemini.google',
                'href="https://accounts.google.com',
                "AuthPortalCookiesUi",
            ]
            is_login_page = any(indicator in html for indicator in login_page_indicators)

            login_text_indicators = ["sign in", "登录"]
            needs_login = any(indicator in html.lower() for indicator in login_text_indicators)

            if is_login_page or needs_login:
                logger.warning(f"[GeminiWeb] 被重定向到登录页面，Cookie 可能无效或已过期")

            # 获取 SNLM0E (AT Token)
            snlm0e_patterns = [
                r'"SNlM0e":"([^"]+)"',
                r'SNlM0e["\s:]+["\']([^"\']+)["\']',
                r'"at":"([^"]+)"',
            ]
            for pattern in snlm0e_patterns:
                match = re.search(pattern, html)
                if match:
                    result["snlm0e"] = match.group(1)
                    logger.info(f"[GeminiWeb] 找到 SNlM0e: {mask_cookie(result['snlm0e'])}")
                    break

            if not result["snlm0e"]:
                logger.warning(f"[GeminiWeb] 未找到 SNlM0e token")
                try:
                    debug_file = "/tmp/gemini_page_debug.html"
                    with open(debug_file, "w", encoding="utf-8") as f:
                        f.write(html)
                    logger.info(f"[GeminiWeb] 页面内容已保存到 {debug_file}")
                except Exception as e:
                    logger.debug(f"[GeminiWeb] 保存调试文件失败: {e}")

            # 获取 PUSH_ID
            push_id_patterns = [
                r'"push[_-]?id["\s:]+["\'](feeds/[a-z0-9]+)["\']',
                r'push[_-]?id["\s:=]+["\'](feeds/[a-z0-9]+)["\']',
                r'feedName["\s:]+["\'](feeds/[a-z0-9]+)["\']',
                r'clientId["\s:]+["\'](feeds/[a-z0-9]+)["\']',
                r'(feeds/[a-z0-9]{14,})',
            ]
            for pattern in push_id_patterns:
                matches = re.findall(pattern, html, re.IGNORECASE)
                if matches:
                    result["push_id"] = matches[0]
                    logger.debug(f"[GeminiWeb] 找到 PUSH_ID: {result['push_id']}")
                    break

            # 获取可用模型列表
            model_patterns = [
                r'"(gemini-[a-z0-9\.\-]+)"',
                r"'(gemini-[a-z0-9\.\-]+)'",
            ]
            models_found = set()
            for pattern in model_patterns:
                matches = re.findall(pattern, html, re.IGNORECASE)
                for m in matches:
                    if any(x in m.lower() for x in ['flash', 'pro', 'ultra', 'nano']):
                        models_found.add(m)

            if models_found:
                result["models"] = sorted(list(models_found))
                logger.debug(f"[GeminiWeb] 找到模型: {result['models']}")

            # 获取模型 ID
            model_id_pattern = r'\["([a-f0-9]{16})","gemini[^"]*(?:flash|pro|thinking)[^"]*"\]'
            model_ids = re.findall(model_id_pattern, html, re.IGNORECASE)
            if model_ids:
                result["model_ids"] = list(set(model_ids))

            if not result.get("model_ids"):
                hex_id_pattern = r'"([a-f0-9]{16})"'
                context_pattern = r'.{0,100}(?:gemini|model|flash|pro|thinking).{0,100}'
                contexts = re.findall(context_pattern, html, re.IGNORECASE)
                hex_ids = set()
                for ctx in contexts:
                    ids = re.findall(hex_id_pattern, ctx)
                    hex_ids.update(ids)
                if hex_ids:
                    result["model_ids"] = list(hex_ids)

            return result

        except Exception as e:
            logger.error(f"[GeminiWeb] 获取 Token 失败: {e}")
            return result

    async def validate_and_create_credential(
        self,
        cookie_str: str,
        account: Optional[str] = None,
    ) -> GeminiWebCredential:
        """
        验证 Cookie 并创建凭证

        Args:
            cookie_str: 完整的 Cookie 字符串
            account: 可选的账号标识

        Returns:
            GeminiWebCredential 凭证对象

        Raises:
            GeminiWebOAuthException: 验证失败时
        """
        if not cookie_str or not cookie_str.strip():
            raise GeminiWebOAuthException(
                message="Cookie 不能为空",
                error_code="EMPTY_COOKIE"
            )

        logger.info(f"[GeminiWeb] 开始验证 Cookie...")

        # 解析 Cookie
        parsed = self.parse_cookie_string(cookie_str)

        # 检查必需字段 (支持 __Secure-1PSID 和 __Secure-3PSID)
        secure_1psid = parsed.get("SECURE_1PSID", "")
        if not secure_1psid:
            raise GeminiWebOAuthException(
                message="Cookie 中缺少 __Secure-1PSID 或 __Secure-3PSID 字段，请确保复制了完整的 Cookie",
                error_code="MISSING_SECURE_PSID"
            )

        logger.debug(f"[GeminiWeb] 解析到 SECURE_1PSID: {mask_cookie(secure_1psid)}")

        # 从页面获取 Token
        tokens = await self.fetch_tokens_from_page(cookie_str)

        if not tokens.get("snlm0e"):
            raise GeminiWebOAuthException(
                message="无法从 Gemini 页面获取 SNlM0e Token，Cookie 可能已过期或无效",
                error_code="SNLM0E_NOT_FOUND"
            )

        # 创建凭证
        credential = GeminiWebCredential(
            secure_1psid=secure_1psid,
            secure_1psidts=parsed.get("SECURE_1PSIDTS", ""),
            secure_1psidcc=parsed.get("SECURE_1PSIDCC", ""),
            sapisid=parsed.get("SAPISID", ""),
            sid=parsed.get("SID", ""),
            hsid=parsed.get("HSID", ""),
            ssid=parsed.get("SSID", ""),
            apisid=parsed.get("APISID", ""),
            nid=parsed.get("NID", ""),
            snlm0e=tokens["snlm0e"],
            push_id=tokens.get("push_id", ""),
            full_cookie=cookie_str,
            gemini_url=tokens.get("gemini_url", self._gemini_url),
            version=self._version,
            models=tokens.get("models", []),
            model_ids=tokens.get("model_ids") if isinstance(tokens.get("model_ids"), dict) else DEFAULT_MODEL_IDS.copy(),
            email=account,
        )

        version_name = "商业版" if self._version == GeminiWebVersion.BUSINESS else "消费者版"
        logger.info(f"[GeminiWeb] 凭证验证成功，account: {account or 'unknown'}，版本: {version_name}")

        return credential

    async def refresh_tokens(self, credential: GeminiWebCredential) -> GeminiWebCredential:
        """
        刷新凭证的 Token（重新从页面获取 SNlM0e）

        Args:
            credential: 现有凭证

        Returns:
            更新后的凭证

        Raises:
            GeminiWebOAuthException: 刷新失败时
        """
        cookie_str = credential.get_cookie_string()

        logger.info(f"[GeminiWeb] 刷新 {self._version.value} 版 Token...")

        # 重新获取 Token
        tokens = await self.fetch_tokens_from_page(cookie_str)

        if not tokens.get("snlm0e"):
            raise GeminiWebOAuthException(
                message="无法刷新 Token，Cookie 可能已过期",
                error_code="REFRESH_FAILED"
            )

        # 更新凭证
        credential.snlm0e = tokens["snlm0e"]
        credential.version = self._version
        if tokens.get("push_id"):
            credential.push_id = tokens["push_id"]
        if tokens.get("models"):
            credential.models = tokens["models"]
        if tokens.get("gemini_url"):
            credential.gemini_url = tokens["gemini_url"]

        version_name = "商业版" if self._version == GeminiWebVersion.BUSINESS else "消费者版"
        logger.info(f"[GeminiWeb] Token 刷新成功，版本: {version_name}")

        return credential

    async def test_credential(self, credential: GeminiWebCredential) -> Tuple[bool, str]:
        """
        测试凭证是否有效

        Args:
            credential: 凭证对象

        Returns:
            (is_valid, message) 元组
        """
        if not credential.is_valid():
            return False, "凭证不完整，缺少必要字段"

        try:
            # 尝试刷新 Token 来验证
            await self.refresh_tokens(credential)
            return True, "凭证有效"
        except GeminiWebOAuthException as e:
            return False, e.message
        except Exception as e:
            return False, f"验证失败: {e}"


# 全局服务实例（按版本分开）
_gemini_web_services: Dict[GeminiWebVersion, GeminiWebOAuthService] = {}


def get_gemini_web_service(version: GeminiWebVersion = GeminiWebVersion.CONSUMER) -> GeminiWebOAuthService:
    """
    获取 Gemini Web OAuth 服务实例
    
    Args:
        version: Gemini 版本（商业版或消费者版）
        
    Returns:
        对应版本的服务实例
    """
    global _gemini_web_services
    if version not in _gemini_web_services:
        _gemini_web_services[version] = GeminiWebOAuthService(version)
    return _gemini_web_services[version]


def get_gemini_web_service_by_credential_type(credential_type: str) -> GeminiWebOAuthService:
    """
    根据凭证类型获取对应的服务实例
    
    Args:
        credential_type: 凭证类型 (oauth-web-b, oauth-web-c, oauth-web)
        
    Returns:
        对应版本的服务实例
    """
    version = CREDENTIAL_TYPE_VERSION_MAP.get(credential_type, GeminiWebVersion.CONSUMER)
    return get_gemini_web_service(version)
