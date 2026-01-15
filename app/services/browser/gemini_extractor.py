"""Gemini 消费者版凭证自动提取器

使用 Playwright 自动化浏览器，提取 Gemini Web 所需的凭证：
- __Secure-1PSID: 主要认证 Cookie
- __Secure-1PSIDTS: 时间戳 Cookie
- SNlM0E: 页面 Token（用于 API 请求）
- SAPISID: API 认证 Cookie
- PUSH_ID: 图片上传所需的 ID
- FULL_COOKIE: 完整的 Cookie 字符串
"""

import asyncio
import re
import time
from typing import Optional, Dict, Any, Callable
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor

from app.core.logger import logger


@dataclass
class GeminiCredentials:
    """Gemini 凭证数据"""
    secure_1psid: str = ""
    secure_1psidts: str = ""
    snlm0e: str = ""
    sapisid: str = ""
    push_id: str = ""
    full_cookie: str = ""
    model_ids: Dict[str, str] = field(default_factory=dict)

    def is_valid(self) -> bool:
        """检查凭证是否有效（至少需要 PSID 和 SNlM0E）"""
        return bool(self.secure_1psid and self.snlm0e)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式（用于保存到凭证存储）"""
        return {
            "SECURE_1PSID": self.secure_1psid,
            "SECURE_1PSIDTS": self.secure_1psidts,
            "SNLM0E": self.snlm0e,
            "SAPISID": self.sapisid,
            "PUSH_ID": self.push_id,
            "FULL_COOKIE": self.full_cookie,
            "MODEL_IDS": self.model_ids,
        }


def _extract_sync(
    headless: bool = False,
    timeout: int = 300,
) -> GeminiCredentials:
    """同步版本的凭证提取（在线程池中运行）"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError(
            "Playwright 未安装。请运行:\n"
            "  uv pip install playwright\n"
            "  playwright install chromium"
        )

    GEMINI_URL = "https://gemini.google.com/app"
    GOOGLE_LOGIN_URL = "https://accounts.google.com"

    credentials = GeminiCredentials()
    browser = None
    context = None
    page = None

    try:
        logger.info("[GeminiExtractor] 正在启动浏览器...")

        with sync_playwright() as p:
            # 启动浏览器（非无头模式）
            browser = p.chromium.launch(
                headless=headless,
                slow_mo=50,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                ]
            )

            # 创建浏览器上下文
            context = browser.new_context(
                viewport={"width": 1280, "height": 800},
                user_agent=(
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                ),
                locale="zh-CN",
                timezone_id="Asia/Shanghai",
            )

            page = context.new_page()

            # 导航到 Gemini
            logger.info("[GeminiExtractor] 正在打开 Gemini 页面...")
            page.goto(GEMINI_URL, wait_until="domcontentloaded", timeout=60000)

            # 等待页面稳定
            time.sleep(1)

            # 检查是否需要登录
            current_url = page.url
            if GOOGLE_LOGIN_URL in current_url:
                logger.info("[GeminiExtractor] 检测到需要登录，请在浏览器中完成登录...")

                # 等待用户登录（URL 变为 Gemini）
                timeout_ms = timeout * 1000
                try:
                    page.wait_for_function(
                        """() => !window.location.href.includes('accounts.google.com')""",
                        timeout=timeout_ms
                    )
                    logger.info("[GeminiExtractor] 登录成功，正在跳转...")

                    page.wait_for_url(
                        lambda url: "gemini.google.com" in url,
                        timeout=30000
                    )
                except Exception as e:
                    raise TimeoutError(f"登录超时（{timeout}秒），请重试") from e

            # 等待页面加载
            logger.info("[GeminiExtractor] 正在等待页面加载...")
            try:
                page.wait_for_load_state("networkidle", timeout=60000)
            except Exception:
                logger.info("[GeminiExtractor] 页面加载中...")
                time.sleep(3)

            # 额外等待
            time.sleep(2)

            # 提取凭证
            logger.info("[GeminiExtractor] 正在提取凭证...")

            # 1. 提取 Cookies
            cookies = context.cookies()
            cookie_dict = {c["name"]: c["value"] for c in cookies}

            credentials.secure_1psid = cookie_dict.get("__Secure-1PSID", "")
            credentials.secure_1psidts = cookie_dict.get("__Secure-1PSIDTS", "")
            credentials.sapisid = cookie_dict.get("SAPISID", "")

            # 构建完整 Cookie 字符串
            google_cookies = [
                c for c in cookies
                if ".google.com" in c.get("domain", "") or "gemini.google.com" in c.get("domain", "")
            ]
            credentials.full_cookie = "; ".join(
                f"{c['name']}={c['value']}" for c in google_cookies
            )

            logger.debug(f"[GeminiExtractor] 提取到 {len(google_cookies)} 个 Cookie")

            # 2. 提取 SNlM0E
            page_content = page.content()

            snlm0e_match = re.search(r'"SNlM0e":"([^"]+)"', page_content)
            if snlm0e_match:
                credentials.snlm0e = snlm0e_match.group(1)
                logger.debug(f"[GeminiExtractor] 提取到 SNlM0E: {credentials.snlm0e[:20]}...")
            else:
                snlm0e_match = re.search(r'SNlM0e.*?:\s*["\']([^"\']+)["\']', page_content)
                if snlm0e_match:
                    credentials.snlm0e = snlm0e_match.group(1)

            # 3. 提取 Push ID
            push_id_match = re.search(r'"FdrFJe":"([^"]+)"', page_content)
            if push_id_match:
                credentials.push_id = push_id_match.group(1)
                logger.debug(f"[GeminiExtractor] 提取到 PUSH_ID: {credentials.push_id[:20]}...")

            # 4. 提取模型 ID（可选）
            model_ids = {}
            flash_match = re.search(r'"flash[^"]*"[^}]*"([a-f0-9]{16})"', page_content, re.IGNORECASE)
            if flash_match:
                model_ids["flash"] = flash_match.group(1)
            pro_match = re.search(r'"pro[^"]*"[^}]*"([a-f0-9]{16})"', page_content, re.IGNORECASE)
            if pro_match:
                model_ids["pro"] = pro_match.group(1)
            thinking_match = re.search(r'"thinking[^"]*"[^}]*"([a-f0-9]{16})"', page_content, re.IGNORECASE)
            if thinking_match:
                model_ids["thinking"] = thinking_match.group(1)
            if model_ids:
                credentials.model_ids = model_ids

            if credentials.is_valid():
                logger.info("[GeminiExtractor] 凭证提取成功！")
            else:
                logger.warning("[GeminiExtractor] 警告：提取的凭证可能不完整")

            return credentials

    except Exception as e:
        logger.error(f"[GeminiExtractor] 提取失败: {str(e)}")
        raise
    finally:
        # 清理资源（在 with 块内自动处理）
        pass


class GeminiCredentialExtractor:
    """Gemini 凭证提取器

    使用 Playwright 自动化浏览器提取 Gemini Web 凭证。
    浏览器以非无头模式运行，允许用户手动完成登录和 2FA。
    """

    def __init__(
        self,
        headless: bool = False,
        timeout: int = 300,
        on_status: Optional[Callable[[str], None]] = None,
    ):
        """初始化提取器

        Args:
            headless: 是否无头模式（建议 False，让用户可以登录）
            timeout: 超时时间（秒）
            on_status: 状态回调函数
        """
        self.headless = headless
        self.timeout = timeout
        self.on_status = on_status or (lambda s: None)

    async def extract(self) -> GeminiCredentials:
        """执行凭证提取（异步包装）

        在线程池中运行同步版本的 Playwright，避免与 FastAPI 事件循环冲突。
        """
        loop = asyncio.get_event_loop()

        # 在线程池中运行同步函数
        with ThreadPoolExecutor(max_workers=1) as executor:
            credentials = await loop.run_in_executor(
                executor,
                _extract_sync,
                self.headless,
                self.timeout,
            )

        return credentials


async def extract_gemini_credentials(
    headless: bool = False,
    timeout: int = 300,
    on_status: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    """便捷函数：提取 Gemini 凭证

    Args:
        headless: 是否无头模式
        timeout: 超时时间（秒）
        on_status: 状态回调

    Returns:
        凭证字典，可直接用于保存到凭证存储
    """
    extractor = GeminiCredentialExtractor(
        headless=headless,
        timeout=timeout,
        on_status=on_status,
    )
    credentials = await extractor.extract()
    return credentials.to_dict()
