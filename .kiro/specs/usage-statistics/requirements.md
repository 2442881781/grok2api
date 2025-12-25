# Requirements Document

## Introduction

本功能为 AiProxy2Api 管理界面新增"用量统计"Tab，用于统计和展示实际的 Token 用量数据。系统将记录每次 API 调用的 prompt_tokens、completion_tokens 和 total_tokens，并提供按时间、模型等维度的统计分析功能。

## Glossary

- **Usage_Statistics_Service**: 后端用量统计服务，负责记录和查询 Token 用量数据
- **Usage_Store**: 前端 Pinia store，管理用量统计状态
- **Usage_View**: 用量统计页面组件
- **Usage_Record**: 单条用量记录，包含时间戳、模型、token 数量等信息
- **Usage_Summary**: 用量汇总数据，包含总计、按模型分组等统计

## Requirements

### Requirement 1: 用量数据记录

**User Story:** As a system administrator, I want the system to automatically record token usage for each API call, so that I can track actual resource consumption.

#### Acceptance Criteria

1. WHEN a chat completion request is processed, THE Usage_Statistics_Service SHALL record the prompt_tokens, completion_tokens, and total_tokens
2. WHEN recording usage data, THE Usage_Statistics_Service SHALL include timestamp, model name, and request identifier
3. WHEN the storage backend is file mode, THE Usage_Statistics_Service SHALL persist usage data to a JSON file
4. WHEN the storage backend is Redis or MySQL, THE Usage_Statistics_Service SHALL persist usage data to the corresponding database
5. IF recording fails, THEN THE Usage_Statistics_Service SHALL log the error and continue processing without affecting the API response

### Requirement 2: 用量数据查询 API

**User Story:** As a frontend developer, I want REST APIs to query usage statistics, so that I can display the data in the management interface.

#### Acceptance Criteria

1. THE Usage_Statistics_Service SHALL provide a GET /api/usage/summary endpoint returning total usage statistics
2. THE Usage_Statistics_Service SHALL provide a GET /api/usage/records endpoint returning paginated usage records
3. WHEN querying records, THE Usage_Statistics_Service SHALL support filtering by date range (start_date, end_date)
4. WHEN querying records, THE Usage_Statistics_Service SHALL support filtering by model name
5. WHEN querying summary, THE Usage_Statistics_Service SHALL return usage grouped by model
6. WHEN querying summary, THE Usage_Statistics_Service SHALL return usage grouped by date (daily aggregation)

### Requirement 3: 用量统计前端页面

**User Story:** As a system administrator, I want a dedicated tab in the management interface to view token usage statistics, so that I can monitor resource consumption.

#### Acceptance Criteria

1. THE Usage_View SHALL be accessible as a new tab named "用量统计" in the ManageView
2. WHEN the tab is activated, THE Usage_View SHALL display a summary card showing total prompt_tokens, completion_tokens, and total_tokens
3. THE Usage_View SHALL display a table of recent usage records with columns: time, model, prompt_tokens, completion_tokens, total_tokens
4. THE Usage_View SHALL provide date range filter controls for querying historical data
5. THE Usage_View SHALL provide a model filter dropdown to filter by specific models
6. WHEN filters are applied, THE Usage_View SHALL refresh the displayed data accordingly

### Requirement 4: 用量数据可视化

**User Story:** As a system administrator, I want visual charts showing usage trends, so that I can quickly understand consumption patterns.

#### Acceptance Criteria

1. THE Usage_View SHALL display a line chart showing daily token usage over time
2. THE Usage_View SHALL display a pie chart showing usage distribution by model
3. WHEN the date range filter changes, THE Usage_View SHALL update the charts accordingly
4. THE Usage_View SHALL use a lightweight charting library compatible with Vue 3

### Requirement 5: 用量数据管理

**User Story:** As a system administrator, I want to manage usage data, so that I can clear old records when needed.

#### Acceptance Criteria

1. THE Usage_Statistics_Service SHALL provide a DELETE /api/usage/clear endpoint to clear usage records
2. WHEN clearing records, THE Usage_Statistics_Service SHALL support clearing records older than a specified date
3. THE Usage_View SHALL provide a "清除数据" button with confirmation dialog
4. WHEN the clear operation succeeds, THE Usage_View SHALL refresh the displayed data

### Requirement 6: 实时用量更新

**User Story:** As a system administrator, I want to see usage data update in near real-time, so that I can monitor current activity.

#### Acceptance Criteria

1. THE Usage_View SHALL provide a refresh button to manually reload usage data
2. THE Usage_View SHALL display the last refresh timestamp
3. WHEN new usage data is recorded, THE Usage_Statistics_Service SHALL update the in-memory cache for fast queries
