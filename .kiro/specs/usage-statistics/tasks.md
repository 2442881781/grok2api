# Implementation Plan: Usage Statistics

## Overview

本实现计划将用量统计功能分解为后端服务、API 端点、前端组件三个主要部分，采用增量开发方式，确保每个步骤都可验证。

## Tasks

- [x] 1. 后端用量统计服务
  - [x] 1.1 创建用量数据模型
    - 在 `app/models/` 创建 `usage_models.py`
    - 定义 `UsageRecord` 和 `UsageSummary` Pydantic 模型
    - _Requirements: 1.1, 1.2_

  - [x] 1.2 实现用量存储层
    - 在 `app/services/usage/` 创建 `storage.py`
    - 实现 `UsageStorage` 基类和 `FileUsageStorage` 实现
    - 支持 JSON 文件存储 (`data/usage.json`)
    - _Requirements: 1.3_

  - [x] 1.3 实现用量统计服务
    - 在 `app/services/usage/` 创建 `service.py`
    - 实现 `UsageStatisticsService` 类
    - 实现 `record_usage()`, `get_summary()`, `get_records()`, `clear_records()` 方法
    - _Requirements: 1.1, 1.2, 1.5_

  - [x] 1.4 编写用量服务单元测试
    - 在 `test/` 创建 `test_usage_service.py`
    - 测试记录、查询、汇总、清除功能
    - _Requirements: 1.1, 1.2, 1.3_

  - [x] 1.5 编写属性测试 - 记录完整性
    - **Property 1: Usage Record Completeness**
    - **Validates: Requirements 1.1, 1.2**

- [x] 2. 后端 API 端点
  - [x] 2.1 创建用量 API 路由
    - 在 `app/api/admin/` 创建 `usage.py`
    - 实现 `GET /api/usage/summary` 端点
    - 实现 `GET /api/usage/records` 端点
    - 实现 `DELETE /api/usage/clear` 端点
    - _Requirements: 2.1, 2.2, 5.1_

  - [x] 2.2 注册路由到主应用
    - 在 `main.py` 中注册 usage router
    - _Requirements: 2.1_

  - [x] 2.3 编写 API 端点测试
    - 在 `test/` 创建 `test_usage_api.py`
    - 测试各端点的请求/响应
    - _Requirements: 2.1, 2.2, 5.1_

  - [x] 2.4 编写属性测试 - 分页一致性
    - **Property 2: Pagination Consistency**
    - **Validates: Requirements 2.2**

  - [x] 2.5 编写属性测试 - 筛选准确性
    - **Property 3: Date Range Filtering Accuracy**
    - **Property 4: Model Filtering Accuracy**
    - **Validates: Requirements 2.3, 2.4**

- [x] 3. Checkpoint - 后端功能验证
  - 确保所有后端测试通过
  - 手动测试 API 端点
  - 如有问题请询问用户

- [x] 4. 集成用量记录到聊天流程
  - [x] 4.1 在 Grok 处理器中集成用量记录
    - 修改 `app/services/grok/processer.py`
    - 在响应完成后调用 `usage_service.record_usage()`
    - _Requirements: 1.1_

  - [x] 4.2 在其他 Provider 中集成用量记录
    - 修改各 Provider 的响应处理
    - 统一调用用量记录服务
    - _Requirements: 1.1_

- [x] 5. 前端 API 层
  - [x] 5.1 创建用量 API 客户端
    - 在 `web/src/api/` 创建 `usage.ts`
    - 实现 `getUsageSummary()`, `getUsageRecords()`, `clearUsageRecords()` 函数
    - _Requirements: 2.1, 2.2, 5.1_

  - [x] 5.2 创建用量类型定义
    - 在 `web/src/types/` 创建 `usage.ts`
    - 定义 `UsageRecord`, `UsageSummary`, `UsageFilters` 接口
    - _Requirements: 2.1, 2.2_

- [x] 6. 前端状态管理
  - [x] 6.1 创建用量 Pinia Store
    - 在 `web/src/stores/` 创建 `usage.ts`
    - 实现状态、actions 和 getters
    - _Requirements: 3.6, 6.1_

  - [x] 6.2 编写 Store 单元测试
    - 在 `web/src/stores/__tests__/` 创建 `usage.test.ts`
    - 测试状态管理逻辑
    - _Requirements: 3.6_

- [x] 7. 前端组件实现
  - [x] 7.1 创建用量汇总卡片组件
    - 在 `web/src/components/usage/` 创建 `UsageSummaryCard.vue`
    - 显示总 prompt_tokens, completion_tokens, total_tokens
    - _Requirements: 3.2_

  - [x] 7.2 创建用量筛选器组件
    - 在 `web/src/components/usage/` 创建 `UsageFilters.vue`
    - 实现日期范围选择和模型下拉筛选
    - _Requirements: 3.4, 3.5_

  - [x] 7.3 创建用量表格组件
    - 在 `web/src/components/usage/` 创建 `UsageTable.vue`
    - 显示分页记录列表
    - _Requirements: 3.3_

  - [x] 7.4 创建用量图表组件
    - 在 `web/src/components/usage/` 创建 `UsageChart.vue`
    - 实现折线图（每日趋势）和饼图（模型分布）
    - 安装 Chart.js 依赖
    - _Requirements: 4.1, 4.2_

  - [x] 7.5 创建用量主视图
    - 在 `web/src/views/` 创建 `UsageView.vue`
    - 组合汇总卡片、筛选器、图表、表格
    - 实现刷新按钮和清除数据功能
    - _Requirements: 3.1, 5.3, 5.4, 6.1, 6.2_

  - [x] 7.6 编写组件单元测试
    - 在 `web/src/components/usage/__tests__/` 创建测试文件
    - 测试各组件渲染和交互
    - _Requirements: 3.2, 3.3, 3.4, 3.5_

- [x] 8. 集成到管理界面
  - [x] 8.1 添加用量统计 Tab
    - 修改 `web/src/views/ManageView.vue`
    - 添加"用量统计"Tab 和对应面板
    - _Requirements: 3.1_

  - [x] 8.2 编写集成测试
    - 测试 Tab 切换和数据加载
    - _Requirements: 3.1, 3.6_

- [x] 9. Checkpoint - 前端功能验证
  - 确保所有前端测试通过
  - 手动测试完整流程
  - 如有问题请询问用户

- [x] 10. 属性测试补充
  - [x] 10.1 编写属性测试 - 汇总计算正确性
    - **Property 5: Summary Aggregation Correctness**
    - **Validates: Requirements 2.5, 2.6**

  - [x] 10.2 编写属性测试 - 清除操作选择性
    - **Property 6: Clear Operation Selectivity**
    - **Validates: Requirements 5.2**

- [x] 11. Final Checkpoint
  - 确保所有测试通过
  - 验证完整的记录-查询-清除流程
  - 如有问题请询问用户

## Notes

- 所有任务均为必选（全面测试模式）
- 后端使用 Python + FastAPI，前端使用 Vue 3 + TypeScript
- 图表库使用 Chart.js（需要安装 `chart.js` 和 `vue-chartjs`）
- 属性测试使用 Hypothesis (Python) 和 fast-check (TypeScript)
- 每个 Checkpoint 确保增量验证
