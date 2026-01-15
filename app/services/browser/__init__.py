"""浏览器自动化服务模块

提供基于 Playwright 的浏览器自动化功能，用于自动获取各服务的凭证。
"""

from app.services.browser.gemini_extractor import GeminiCredentialExtractor

__all__ = ["GeminiCredentialExtractor"]
