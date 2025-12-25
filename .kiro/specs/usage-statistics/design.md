# Design Document

## Overview

本设计文档描述 AiProxy2Api 用量统计功能的技术架构和实现方案。该功能将记录每次 API 调用的 Token 用量，并提供查询、统计和可视化展示能力。

系统采用与现有存储层一致的架构，支持 File、MySQL、Redis 三种存储模式，前端使用 Vue 3 + TypeScript 实现。

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      Frontend (Vue 3)                        │
├─────────────────────────────────────────────────────────────┤
│  ManageView                                                  │
│  ├── TokensPanel                                             │
│  ├── SettingsPanel                                           │
│  ├── ChatPanel                                               │
│  └── UsagePanel (NEW)                                        │
│       ├── UsageSummaryCard                                   │
│       ├── UsageChart (Line + Pie)                            │
│       ├── UsageFilters                                       │
│       └── UsageTable                                         │
├─────────────────────────────────────────────────────────────┤
│                      API Layer (FastAPI)                     │
├─────────────────────────────────────────────────────────────┤
│  /api/usage/summary    GET  - 获取汇总统计                    │
│  /api/usage/records    GET  - 获取分页记录                    │
│  /api/usage/clear      DELETE - 清除历史数据                  │
├─────────────────────────────────────────────────────────────┤
│                   Usage Statistics Service                   │
│  ├── record_usage()     - 记录用量                           │
│  ├── get_summary()      - 获取汇总                           │
│  ├── get_records()      - 获取记录                           │
│  └── clear_records()    - 清除记录                           │
├─────────────────────────────────────────────────────────────┤
│                      Storage Layer                           │
│  ├── FileStorage    (data/usage.json)                        │
│  ├── MySQLStorage   (usage_records table)                    │
│  └── RedisStorage   (grok:usage key)                         │
└─────────────────────────────────────────────────────────────┘
```

## Components and Interfaces

### Backend Components

#### 1. UsageRecord Model

```python
from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class UsageRecord(BaseModel):
    """单条用量记录"""
    id: str                          # UUID
    timestamp: datetime              # 记录时间
    model: str                       # 模型名称
    prompt_tokens: int               # 输入 token 数
    completion_tokens: int           # 输出 token 数
    total_tokens: int                # 总 token 数
    request_id: Optional[str] = None # 请求 ID
    
class UsageSummary(BaseModel):
    """用量汇总"""
    total_prompt_tokens: int
    total_completion_tokens: int
    total_tokens: int
    total_requests: int
    by_model: dict[str, dict]        # 按模型分组
    by_date: dict[str, dict]         # 按日期分组
```

#### 2. UsageStatisticsService

```python
class UsageStatisticsService:
    """用量统计服务"""
    
    async def record_usage(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        request_id: Optional[str] = None
    ) -> None:
        """记录一次 API 调用的用量"""
        
    async def get_summary(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        model: Optional[str] = None
    ) -> UsageSummary:
        """获取用量汇总"""
        
    async def get_records(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        model: Optional[str] = None,
        page: int = 1,
        page_size: int = 50
    ) -> tuple[list[UsageRecord], int]:
        """获取分页记录，返回 (records, total_count)"""
        
    async def clear_records(
        self,
        before_date: Optional[datetime] = None
    ) -> int:
        """清除记录，返回删除数量"""
```

#### 3. API Endpoints

```python
# GET /api/usage/summary
@router.get("/api/usage/summary")
async def get_usage_summary(
    start_date: Optional[str] = None,  # ISO format
    end_date: Optional[str] = None,
    model: Optional[str] = None,
    _: bool = Depends(verify_admin_session)
) -> Dict[str, Any]:
    """获取用量汇总"""

# GET /api/usage/records
@router.get("/api/usage/records")
async def get_usage_records(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    model: Optional[str] = None,
    page: int = 1,
    page_size: int = 50,
    _: bool = Depends(verify_admin_session)
) -> Dict[str, Any]:
    """获取分页记录"""

# DELETE /api/usage/clear
@router.delete("/api/usage/clear")
async def clear_usage_records(
    before_date: Optional[str] = None,
    _: bool = Depends(verify_admin_session)
) -> Dict[str, Any]:
    """清除历史记录"""
```

### Frontend Components

#### 1. UsageView.vue

主视图组件，包含汇总卡片、图表和记录表格。

```typescript
interface UsageViewProps {
  embedded?: boolean  // 是否嵌入模式
}
```

#### 2. UsageSummaryCard.vue

显示总用量统计的卡片组件。

```typescript
interface UsageSummaryProps {
  summary: {
    total_prompt_tokens: number
    total_completion_tokens: number
    total_tokens: number
    total_requests: number
  }
  loading: boolean
}
```

#### 3. UsageChart.vue

图表组件，使用 Chart.js 或 ECharts 轻量版。

```typescript
interface UsageChartProps {
  dailyData: Array<{ date: string; tokens: number }>
  modelData: Array<{ model: string; tokens: number }>
}
```

#### 4. UsageFilters.vue

筛选控件组件。

```typescript
interface UsageFiltersProps {
  models: string[]
  modelValue: {
    startDate: string | null
    endDate: string | null
    model: string | null
  }
}
```

#### 5. UsageTable.vue

用量记录表格组件。

```typescript
interface UsageTableProps {
  records: UsageRecord[]
  loading: boolean
  total: number
  page: number
  pageSize: number
}
```

#### 6. Pinia Store (usage.ts)

```typescript
interface UsageState {
  summary: UsageSummary | null
  records: UsageRecord[]
  total: number
  loading: boolean
  lastRefresh: Date | null
  filters: {
    startDate: string | null
    endDate: string | null
    model: string | null
  }
  pagination: {
    page: number
    pageSize: number
  }
}
```

## Data Models

### Storage Schema

#### File Storage (data/usage.json)

```json
{
  "records": [
    {
      "id": "uuid-string",
      "timestamp": "2025-12-25T10:30:00Z",
      "model": "grok-4",
      "prompt_tokens": 150,
      "completion_tokens": 200,
      "total_tokens": 350,
      "request_id": "req-123"
    }
  ],
  "updated_at": "2025-12-25T10:30:00Z"
}
```

#### MySQL Schema

```sql
CREATE TABLE IF NOT EXISTS usage_records (
    id VARCHAR(36) PRIMARY KEY,
    timestamp DATETIME NOT NULL,
    model VARCHAR(100) NOT NULL,
    prompt_tokens INT NOT NULL DEFAULT 0,
    completion_tokens INT NOT NULL DEFAULT 0,
    total_tokens INT NOT NULL DEFAULT 0,
    request_id VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_timestamp (timestamp),
    INDEX idx_model (model)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
```

#### Redis Schema

```
Key: grok:usage
Type: List (LPUSH for new records)
Value: JSON string of UsageRecord

Key: grok:usage:summary
Type: Hash
Fields: total_prompt_tokens, total_completion_tokens, total_tokens, total_requests
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Usage Record Completeness

*For any* API call that completes successfully, the recorded usage record SHALL contain all required fields (id, timestamp, model, prompt_tokens, completion_tokens, total_tokens) with valid values.

**Validates: Requirements 1.1, 1.2**

### Property 2: Pagination Consistency

*For any* query with pagination parameters (page, page_size), the returned records count SHALL be less than or equal to page_size, and the total count SHALL equal the sum of all pages' records.

**Validates: Requirements 2.2**

### Property 3: Date Range Filtering Accuracy

*For any* query with date range filters (start_date, end_date), all returned records SHALL have timestamps within the specified range (inclusive).

**Validates: Requirements 2.3**

### Property 4: Model Filtering Accuracy

*For any* query with model filter, all returned records SHALL have the model field matching the filter value.

**Validates: Requirements 2.4**

### Property 5: Summary Aggregation Correctness

*For any* set of usage records, the summary totals SHALL equal the sum of individual record values, and the by_model grouping SHALL correctly partition records by model name.

**Validates: Requirements 2.5, 2.6**

### Property 6: Clear Operation Selectivity

*For any* clear operation with before_date parameter, only records with timestamp before the specified date SHALL be deleted, and records after SHALL remain unchanged.

**Validates: Requirements 5.2**

### Property 7: Cache Consistency

*For any* new usage record, the in-memory cache SHALL be updated to include the new record before the record_usage() call returns.

**Validates: Requirements 6.3**

## Error Handling

### Backend Error Handling

1. **Storage Failures**
   - 记录失败时记录日志但不影响 API 响应
   - 查询失败时返回 500 错误和详细信息

2. **Invalid Parameters**
   - 无效日期格式返回 400 错误
   - 无效分页参数使用默认值

3. **Data Integrity**
   - Token 数量为负数时记录为 0
   - 缺失字段使用默认值

### Frontend Error Handling

1. **API Errors**
   - 显示错误提示 toast
   - 保留上次成功的数据

2. **Loading States**
   - 显示加载指示器
   - 禁用交互按钮

## Testing Strategy

### Unit Tests

1. **UsageStatisticsService**
   - 测试 record_usage() 正确创建记录
   - 测试 get_summary() 正确聚合数据
   - 测试 get_records() 分页和筛选
   - 测试 clear_records() 选择性删除

2. **API Endpoints**
   - 测试各端点的请求/响应格式
   - 测试认证保护
   - 测试参数验证

3. **Frontend Components**
   - 测试组件渲染
   - 测试用户交互
   - 测试状态管理

### Property-Based Tests

使用 Hypothesis (Python) 和 fast-check (TypeScript) 进行属性测试：

1. **Property 1**: 生成随机 API 调用参数，验证记录完整性
2. **Property 2**: 生成随机分页参数，验证分页一致性
3. **Property 3**: 生成随机日期范围和记录，验证筛选准确性
4. **Property 4**: 生成随机模型名和记录，验证模型筛选
5. **Property 5**: 生成随机记录集，验证汇总计算
6. **Property 6**: 生成随机记录和清除日期，验证选择性删除
7. **Property 7**: 生成随机记录，验证缓存更新

### Integration Tests

1. 测试完整的记录-查询-清除流程
2. 测试不同存储模式的一致性
3. 测试前后端集成
