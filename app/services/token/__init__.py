"""
Token Management Module - 统一凭证管理

支持多 Provider 的凭证管理，使用 CredentialStorage 接口。
"""

from app.services.token.manager_v2 import (
    CredentialManager,
    credential_manager,
    TokenType,
    TokenStatus,
    PROVIDER_TOKEN_TYPES,
    MAX_FAILURES,
)

__all__ = [
    "CredentialManager",
    "credential_manager",
    "TokenType",
    "TokenStatus",
    "PROVIDER_TOKEN_TYPES",
    "MAX_FAILURES",
]
