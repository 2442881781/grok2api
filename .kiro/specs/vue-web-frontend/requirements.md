# Requirements Document

## Introduction

本项目旨在为 Grok2API 后端服务开发一个独立的 Vue.js Web 前端管理界面，替代现有的原生 HTML/JS 实现。新前端将提供更好的用户体验、更易维护的代码结构，并与后端 REST API 完全解耦。

## Glossary

- **Vue_App**: 基于 Vue 3 的单页应用程序
- **Token**: Grok API 的认证凭证，分为普通(sso)和高级(ssoSuper)两种类型
- **Admin_Session**: 管理员登录后获取的会话令牌，用于 API 认证
- **Cache**: 服务端存储的图片和视频缓存文件
- **Settings**: 系统全局配置和 Grok 相关配置

## Requirements

### Requirement 1: 项目初始化与技术栈配置

**User Story:** As a developer, I want to set up a modern Vue.js project with proper tooling, so that I can develop and maintain the frontend efficiently.

#### Acceptance Criteria

1. THE Vue_App SHALL use Vue 3 with Composition API and TypeScript
2. THE Vue_App SHALL use Vite as the build tool for fast development experience
3. THE Vue_App SHALL use Vue Router for client-side routing
4. THE Vue_App SHALL use Pinia for state management
5. THE Vue_App SHALL use Tailwind CSS for styling to maintain visual consistency with existing design
6. THE Vue_App SHALL use Axios for HTTP requests with interceptors for authentication
7. THE Vue_App SHALL be configured with ESLint and Prettier for code quality

### Requirement 2: 用户认证

**User Story:** As an administrator, I want to securely log in to the management console, so that I can access protected features.

#### Acceptance Criteria

1. WHEN a user visits the application without authentication THEN the Vue_App SHALL redirect to the login page
2. WHEN a user submits valid credentials THEN the Vue_App SHALL store the Admin_Session token and redirect to the dashboard
3. WHEN a user submits invalid credentials THEN the Vue_App SHALL display an error message
4. WHEN a user clicks logout THEN the Vue_App SHALL clear the Admin_Session and redirect to login
5. WHEN an API request returns 401 Unauthorized THEN the Vue_App SHALL clear the session and redirect to login
6. THE Vue_App SHALL persist the Admin_Session in localStorage for session recovery

### Requirement 3: Token 管理

**User Story:** As an administrator, I want to manage API tokens, so that I can control access to the Grok API service.

#### Acceptance Criteria

1. WHEN the Token management page loads THEN the Vue_App SHALL display statistics cards showing total, active, unused, limited, and expired token counts
2. WHEN the Token management page loads THEN the Vue_App SHALL display a table with all tokens including: token value, type, status, remaining queries, tags, notes, and creation time
3. WHEN a user clicks the add button THEN the Vue_App SHALL display a modal for batch adding tokens with type selection
4. WHEN a user selects tokens and clicks delete THEN the Vue_App SHALL confirm and batch delete the selected tokens
5. WHEN a user clicks on a token's tag field THEN the Vue_App SHALL allow inline editing of tags
6. WHEN a user clicks on a token's note field THEN the Vue_App SHALL allow inline editing of notes
7. WHEN a user selects filter options THEN the Vue_App SHALL filter the token list by type, status, or tag
8. WHEN a user clicks the test button on a token THEN the Vue_App SHALL test the token validity and display the result
9. WHEN a user clicks refresh THEN the Vue_App SHALL reload the token list from the server

### Requirement 4: 系统配置管理

**User Story:** As an administrator, I want to configure system settings, so that I can customize the service behavior.

#### Acceptance Criteria

1. WHEN the Settings page loads THEN the Vue_App SHALL display global configuration options including: admin credentials, log level
2. WHEN the Settings page loads THEN the Vue_App SHALL display media settings including: image mode, base URL, cache limits
3. WHEN the Settings page loads THEN the Vue_App SHALL display Grok configuration including: API key, statsig ID, proxy settings, timeout settings
4. WHEN a user modifies settings and clicks save THEN the Vue_App SHALL persist the changes to the server
5. WHEN the Settings page loads THEN the Vue_App SHALL display current cache sizes for images and videos
6. WHEN a user clicks clear cache buttons THEN the Vue_App SHALL clear the specified cache type and update the display

### Requirement 5: Chat 测试功能

**User Story:** As an administrator, I want to test the chat API directly from the console, so that I can verify the service is working correctly.

#### Acceptance Criteria

1. WHEN the Chat test page loads THEN the Vue_App SHALL display a chat interface with message input
2. WHEN a user sends a message THEN the Vue_App SHALL call the chat API and display the streaming response
3. WHEN a user selects a model THEN the Vue_App SHALL use that model for subsequent requests
4. THE Vue_App SHALL display the conversation history within the current session
5. WHEN a user clicks clear THEN the Vue_App SHALL reset the conversation

### Requirement 6: UI/UX 设计

**User Story:** As a user, I want a clean and responsive interface, so that I can efficiently manage the system.

#### Acceptance Criteria

1. THE Vue_App SHALL maintain visual consistency with the existing admin interface design (shadcn/ui style)
2. THE Vue_App SHALL be responsive and work on desktop and tablet devices
3. THE Vue_App SHALL display loading states during API requests
4. THE Vue_App SHALL display toast notifications for success and error messages
5. THE Vue_App SHALL support Chinese language interface
6. WHEN an error occurs THEN the Vue_App SHALL display user-friendly error messages

### Requirement 7: API 集成

**User Story:** As a developer, I want a well-structured API layer, so that I can easily maintain and extend the frontend.

#### Acceptance Criteria

1. THE Vue_App SHALL implement an API service layer with typed request/response interfaces
2. THE Vue_App SHALL include request interceptors for adding Authorization headers
3. THE Vue_App SHALL include response interceptors for handling common errors
4. THE Vue_App SHALL support configurable API base URL for different environments
5. WHEN the backend is unavailable THEN the Vue_App SHALL display appropriate error messages

### Requirement 8: 构建与部署

**User Story:** As a developer, I want to build and deploy the frontend independently, so that I can iterate quickly without affecting the backend.

#### Acceptance Criteria

1. THE Vue_App SHALL build to static files that can be served by any web server
2. THE Vue_App SHALL support environment-specific configuration via .env files
3. THE Vue_App SHALL generate optimized production builds with code splitting
4. THE Vue_App SHALL be deployable alongside the existing FastAPI backend or separately
