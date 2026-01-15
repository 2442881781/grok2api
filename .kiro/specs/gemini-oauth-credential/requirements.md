# Requirements Document

## Introduction

本功能为凭证管理系统添加 Gemini OAuth 凭证支持。用户可以通过 Google OAuth 2.0 授权流程添加 Gemini 凭证，系统自动管理 Token 的刷新和生命周期，实现与现有 API Key 凭证的统一管理。

## Glossary

- **OAuth_Service**: Google OAuth 2.0 授权服务，负责处理授权流程和 Token 交换
- **Token_Cache**: Token 缓存服务，负责存储和自动刷新 OAuth Token
- **Credential_Storage**: 凭证存储层，统一管理所有类型的凭证
- **Gemini_Provider**: Gemini API 调用服务，使用凭证发起请求
- **Access_Token**: Google OAuth 访问令牌，用于调用 Gemini API
- **Refresh_Token**: Google OAuth 刷新令牌，用于获取新的 Access Token
- **PKCE**: Proof Key for Code Exchange，OAuth 2.0 安全扩展

## Requirements

### Requirement 1: OAuth 授权流程

**User Story:** As a user, I want to add Gemini credentials through Google OAuth login, so that I can use my Google account to access Gemini API without manually managing API keys.

#### Acceptance Criteria

1. WHEN a user clicks the "Google OAuth Login" button, THE OAuth_Service SHALL generate an authorization URL with PKCE parameters and redirect the user to Google's authorization page
2. WHEN the user completes authorization on Google's page, THE OAuth_Service SHALL receive the authorization code via callback
3. WHEN the OAuth_Service receives a valid authorization code, THE OAuth_Service SHALL exchange it for access_token and refresh_token
4. WHEN token exchange is successful, THE Credential_Storage SHALL store the credential with provider="gemini" and credential_type="oauth"
5. IF the authorization fails or is cancelled, THEN THE OAuth_Service SHALL return an appropriate error message to the user
6. WHEN storing OAuth credentials, THE Credential_Storage SHALL store the refresh_token for later use

### Requirement 2: Token 自动刷新

**User Story:** As a system administrator, I want OAuth tokens to be automatically refreshed before expiration, so that API calls never fail due to expired tokens.

#### Acceptance Criteria

1. THE Token_Cache SHALL check all OAuth credentials' token expiration status every 60 seconds
2. WHEN an access_token is within 5 minutes of expiration, THE Token_Cache SHALL automatically refresh it using the refresh_token
3. WHEN token refresh succeeds, THE Token_Cache SHALL update the cached access_token and its expiration time
4. IF token refresh fails, THEN THE Token_Cache SHALL retry with exponential backoff (max 3 retries)
5. IF all refresh retries fail, THEN THE Credential_Storage SHALL mark the credential status as "失效"
6. WHEN a credential is marked as "失效", THE System SHALL notify the user through the UI

### Requirement 3: 凭证类型扩展

**User Story:** As a developer, I want the credential system to support multiple credential types for Gemini, so that users can choose between OAuth and API Key based on their needs.

#### Acceptance Criteria

1. THE Credential_Storage SHALL support credential_type values of "keys" and "oauth" for provider="gemini"
2. WHEN adding a Gemini credential, THE AddCredentialModal SHALL allow users to choose between "API Key" and "OAuth Login"
3. WHEN displaying Gemini credentials, THE CredentialTable SHALL show the credential type (API Key or OAuth)
4. WHEN using OAuth credentials for API calls, THE Gemini_Provider SHALL retrieve the current access_token from Token_Cache
5. WHEN an OAuth credential's access_token is not cached, THE Gemini_Provider SHALL refresh it before making the API call

### Requirement 4: OAuth 凭证管理

**User Story:** As a user, I want to manage my OAuth credentials like other credentials, so that I can view status, refresh tokens manually, and delete credentials when needed.

#### Acceptance Criteria

1. WHEN viewing OAuth credentials, THE CredentialTable SHALL display the associated Google email/account
2. WHEN viewing OAuth credentials, THE CredentialTable SHALL show token expiration status (valid, expiring soon, expired)
3. WHEN a user clicks "Refresh Token" on an OAuth credential, THE System SHALL manually trigger a token refresh
4. WHEN a user deletes an OAuth credential, THE Credential_Storage SHALL remove both the credential record and cached tokens
5. THE CredentialFilters SHALL allow filtering by credential_type (API Key, OAuth, All)

### Requirement 5: 健康检查

**User Story:** As a system administrator, I want to monitor the health of OAuth credentials, so that I can identify and fix issues before they affect API calls.

#### Acceptance Criteria

1. THE Token_Cache SHALL track the last successful API call time for each OAuth credential
2. WHEN an OAuth credential fails 3 consecutive API calls, THE Credential_Storage SHALL mark it as "限流中" or "失效" based on error type
3. WHEN a user triggers a health check, THE System SHALL attempt a test API call and update the credential status
4. THE CredentialStats SHALL display separate counts for OAuth and API Key credentials
5. WHEN displaying health status, THE CredentialCard SHALL show error count and last error message

### Requirement 6: 配置管理

**User Story:** As a system administrator, I want to configure OAuth client credentials, so that the system can authenticate with Google's OAuth service.

#### Acceptance Criteria

1. THE System SHALL read Google OAuth client_id and client_secret from configuration file or environment variables
2. THE System SHALL support configuring OAuth redirect_uri for different deployment environments
3. IF OAuth client credentials are not configured, THEN THE AddCredentialModal SHALL hide the OAuth login option
4. THE System SHALL validate OAuth configuration on startup and log warnings if incomplete

### Requirement 7: 安全性

**User Story:** As a security-conscious user, I want my OAuth credentials to be stored securely, so that my Google account access is protected.

#### Acceptance Criteria

1. WHEN transmitting OAuth tokens, THE System SHALL use HTTPS only
2. THE OAuth_Service SHALL use PKCE flow to prevent authorization code interception attacks
3. THE System SHALL implement state parameter validation to prevent CSRF attacks
4. WHEN logging, THE System SHALL mask sensitive token values

