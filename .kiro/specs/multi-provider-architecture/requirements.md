# Requirements Document

## Introduction

本项目旨在将现有的 Grok 单一提供商架构重构为支持多 AI 提供商的可扩展架构。新架构将支持 Grok、OpenAI、Claude、Gemini 等多个 AI 服务提供商，通过统一的 OpenAI 兼容 API 接口对外提供服务，并在前端提供动态的多提供商配置管理界面。

## Glossary

- **Provider**: AI 服务提供商，如 Grok、OpenAI、Claude、Gemini
- **Provider_Registry**: 提供商注册中心，管理所有已注册的 Provider 实例
- **Base_Provider**: 所有 Provider 的抽象基类，定义统一接口
- **Model_Router**: 模型路由器，根据请求的模型名称将请求分发到对应的 Provider
- **Provider_Config**: 单个提供商的配置信息，包括 API Key、代理、超时等
- **Token_Pool**: 令牌池，管理某个 Provider 的多个认证令牌
- **Settings_Page**: 前端配置管理页面，支持动态添加/编辑/删除 Provider 配置

## Requirements

### Requirement 1: Provider 抽象层设计

**User Story:** As a developer, I want a unified provider abstraction layer, so that I can easily add new AI providers without modifying core logic.

#### Acceptance Criteria

1. THE Base_Provider SHALL define abstract methods for: `chat_completion`, `list_models`, `validate_token`
2. THE Base_Provider SHALL define common properties: `name`, `display_name`, `supported_models`, `config_schema`
3. WHEN a new Provider is implemented THEN it SHALL inherit from Base_Provider and implement all abstract methods
4. THE Base_Provider SHALL handle common logic including: request retry, error handling, rate limiting
5. WHEN a Provider encounters an error THEN it SHALL raise a standardized ProviderException with error code and context
6. THE Base_Provider SHALL support both streaming and non-streaming responses through a unified interface

### Requirement 2: Provider 注册与发现

**User Story:** As a system administrator, I want providers to be automatically discovered and registered, so that I can enable/disable providers without code changes.

#### Acceptance Criteria

1. THE Provider_Registry SHALL maintain a dictionary of all registered Provider instances
2. WHEN the application starts THEN the Provider_Registry SHALL auto-discover and register all available Providers
3. WHEN a Provider is registered THEN the Provider_Registry SHALL validate its configuration completeness
4. THE Provider_Registry SHALL support enabling/disabling individual Providers at runtime
5. WHEN a disabled Provider receives a request THEN the system SHALL return a "provider disabled" error
6. THE Provider_Registry SHALL expose methods to: `get_provider(name)`, `list_providers()`, `is_enabled(name)`

### Requirement 3: 模型路由

**User Story:** As an API consumer, I want to specify which provider to use for a model, so that I can control exactly which service handles my request.

#### Acceptance Criteria

1. THE Model_Router SHALL use a `provider/model` naming convention (e.g., `grok/grok-3`, `openai/gpt-4`, `claude/claude-3-opus`)
2. WHEN a model name includes provider prefix THEN the Model_Router SHALL route to the specified Provider
3. WHEN a model name has no provider prefix THEN the Model_Router SHALL use a configurable default Provider for that model
4. WHEN a model name is not found THEN the Model_Router SHALL return a "model not found" error with available models list
5. THE Model_Router SHALL support configuring default provider mappings for common model names (e.g., `gpt-4` defaults to `openai`)
6. THE `/v1/models` endpoint SHALL return models with full `provider/model` format and also list available aliases
7. WHEN the same model is available from multiple Providers THEN each SHALL be listed separately (e.g., `openai/gpt-4`, `azure/gpt-4`)

### Requirement 4: Grok Provider 实现

**User Story:** As a user, I want to continue using Grok models through the new architecture, so that existing functionality is preserved.

#### Acceptance Criteria

1. THE Grok_Provider SHALL implement Base_Provider interface with all existing Grok functionality
2. THE Grok_Provider SHALL support all current models: grok-3, grok-3-vision, grok-4.1, grok-imagine-0.9, etc.
3. THE Grok_Provider SHALL preserve existing token pool management with sso/ssoSuper types
4. THE Grok_Provider SHALL maintain current proxy, CF clearance, and statsig configuration options
5. WHEN migrating from old architecture THEN existing Grok configurations SHALL work without modification
6. THE Grok_Provider SHALL support image upload and video generation features

### Requirement 5: OpenAI Provider 实现

**User Story:** As a user, I want to use OpenAI models through the same API, so that I can access GPT models alongside Grok.

#### Acceptance Criteria

1. THE OpenAI_Provider SHALL implement Base_Provider interface for OpenAI API
2. THE OpenAI_Provider SHALL support models: gpt-4, gpt-4-turbo, gpt-4o, gpt-3.5-turbo, o1, o1-mini
3. THE OpenAI_Provider SHALL support configuration: api_key, base_url, organization_id, timeout
4. THE OpenAI_Provider SHALL handle OpenAI-specific rate limiting and error responses
5. WHEN using OpenAI THEN the Provider SHALL pass through requests with minimal transformation
6. THE OpenAI_Provider SHALL support vision capabilities for compatible models

### Requirement 6: Claude Provider 实现

**User Story:** As a user, I want to use Claude models through the same API, so that I can access Anthropic's models.

#### Acceptance Criteria

1. THE Claude_Provider SHALL implement Base_Provider interface for Anthropic API
2. THE Claude_Provider SHALL support models: claude-3-opus, claude-3-sonnet, claude-3-haiku, claude-3.5-sonnet
3. THE Claude_Provider SHALL transform OpenAI format requests to Anthropic format
4. THE Claude_Provider SHALL transform Anthropic format responses to OpenAI format
5. THE Claude_Provider SHALL support configuration: api_key, base_url, max_tokens, timeout
6. WHEN Claude returns thinking/reasoning content THEN the Provider SHALL format it consistently with other providers

### Requirement 7: Gemini Provider 实现

**User Story:** As a user, I want to use Google's Gemini models through the same API, so that I can access Google's AI capabilities.

#### Acceptance Criteria

1. THE Gemini_Provider SHALL implement Base_Provider interface for Google AI API
2. THE Gemini_Provider SHALL support models: gemini-pro, gemini-pro-vision, gemini-1.5-pro, gemini-1.5-flash
3. THE Gemini_Provider SHALL transform OpenAI format requests to Gemini format
4. THE Gemini_Provider SHALL transform Gemini format responses to OpenAI format
5. THE Gemini_Provider SHALL support configuration: api_key, project_id, location, timeout
6. THE Gemini_Provider SHALL handle Google-specific safety settings and content filtering

### Requirement 8: 多提供商配置存储

**User Story:** As a system administrator, I want to store configurations for multiple providers, so that I can manage all providers from a single configuration file.

#### Acceptance Criteria

1. THE configuration file SHALL support a `providers` section with nested provider configurations
2. WHEN a Provider configuration is missing required fields THEN the system SHALL log a warning and disable that Provider
3. THE configuration SHALL support provider-specific fields defined by each Provider's config_schema
4. WHEN configuration is updated THEN the system SHALL hot-reload affected Providers without restart
5. THE configuration SHALL support environment variable substitution for sensitive values (e.g., `${OPENAI_API_KEY}`)
6. THE storage layer SHALL persist provider configurations using the existing storage abstraction (file/mysql/redis)

### Requirement 9: 前端动态配置界面

**User Story:** As an administrator, I want to configure all providers from the web interface, so that I don't need to edit configuration files manually.

#### Acceptance Criteria

1. THE Settings_Page SHALL display a tab or section for each registered Provider
2. WHEN a Provider is registered THEN the Settings_Page SHALL dynamically render its configuration form based on config_schema
3. THE Settings_Page SHALL support adding new Provider configurations
4. THE Settings_Page SHALL support editing existing Provider configurations
5. THE Settings_Page SHALL support enabling/disabling individual Providers with a toggle
6. WHEN a Provider configuration is saved THEN the Settings_Page SHALL validate required fields before submission
7. THE Settings_Page SHALL display Provider status (enabled/disabled/error) with visual indicators

### Requirement 10: 前端模型选择器

**User Story:** As a user, I want to see all available models grouped by provider in the chat interface, so that I can easily select the model I want to use.

#### Acceptance Criteria

1. THE Chat_Page model selector SHALL group models by Provider with clear visual separation
2. WHEN models are displayed THEN they SHALL show the Provider name as a group header with provider icon/logo
3. THE model selector SHALL only show models from enabled Providers
4. WHEN a Provider is disabled THEN its models SHALL be removed from the selector
5. THE model selector SHALL display models using `provider/model` format for clarity
6. THE model selector SHALL indicate model capabilities (vision, reasoning, etc.) with icons or badges
7. WHEN the selected model becomes unavailable THEN the Chat_Page SHALL prompt user to select a different model
8. THE model selector SHALL support search/filter functionality to quickly find models

### Requirement 11: 错误处理与降级

**User Story:** As a user, I want graceful error handling when a provider fails, so that I can understand what went wrong and take action.

#### Acceptance Criteria

1. WHEN a Provider request fails THEN the system SHALL return a standardized error response with provider name and error details
2. WHEN a Provider is temporarily unavailable THEN the system SHALL implement exponential backoff retry
3. THE system SHALL log all Provider errors with context for debugging
4. WHEN all tokens for a Provider are exhausted THEN the system SHALL return a clear "rate limited" error
5. THE frontend SHALL display provider-specific error messages in a user-friendly format
6. WHEN a Provider configuration is invalid THEN the system SHALL disable that Provider and log the reason

### Requirement 12: Token 池扩展

**User Story:** As an administrator, I want to manage tokens for each provider separately, so that I can control access and monitor usage per provider.

#### Acceptance Criteria

1. THE Token management page SHALL support filtering tokens by Provider
2. WHEN adding tokens THEN the user SHALL select which Provider the tokens belong to
3. THE Token statistics SHALL show counts per Provider
4. THE Token table SHALL display a Provider column
5. WHEN testing a token THEN the system SHALL use the appropriate Provider's validation method
6. THE Token pool SHALL support provider-specific token formats and validation rules
