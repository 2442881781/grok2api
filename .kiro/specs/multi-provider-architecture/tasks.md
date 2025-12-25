# Implementation Plan: Multi-Provider Architecture

## Overview

本实现计划将现有 Grok 单一提供商架构重构为支持多 AI 提供商的可扩展架构。采用分阶段实施策略，确保每个阶段都可独立测试和验证，同时保持现有功能的向后兼容性。

## Tasks

- [x] 1. 创建 Provider 抽象层基础设施
  - [x] 1.1 创建 Provider 基础类和接口定义
    - 创建 `app/services/providers/base.py`
    - 定义 `ProviderCapability` 枚举
    - 定义 `ModelInfo` 和 `ProviderConfig` 数据类
    - 定义 `BaseProvider` 抽象基类
    - _Requirements: 1.1, 1.2, 1.3, 1.6_
  - [x] 1.2 编写 Provider 接口属性测试
    - **Property 1: Provider Interface Compliance**
    - **Validates: Requirements 1.1, 1.2, 1.3**
  - [x] 1.3 创建 ProviderException 异常类
    - 创建 `app/core/exception.py` 扩展
    - 定义标准错误码枚举
    - 实现异常上下文封装
    - _Requirements: 1.5, 11.1_
  - [x] 1.4 编写错误处理属性测试
    - **Property 9: Error Response Standardization**
    - **Validates: Requirements 1.5, 11.1**

- [x] 2. 实现 Provider Registry
  - [x] 2.1 创建 Provider Registry 单例
    - 创建 `app/services/providers/registry.py`
    - 实现 `register()`, `unregister()`, `get_provider()` 方法
    - 实现 `list_providers()`, `list_enabled_providers()` 方法
    - 实现 `list_all_models()` 方法
    - _Requirements: 2.1, 2.2, 2.6_
  - [x] 2.2 编写 Registry 操作属性测试
    - **Property 2: Provider Registry Operations**
    - **Validates: Requirements 2.1, 2.6**
  - [x] 2.3 实现 Provider 启用/禁用功能
    - 添加 `enable()`, `disable()`, `is_enabled()` 方法
    - 实现禁用 Provider 的请求拦截
    - _Requirements: 2.4, 2.5_
  - [x] 2.4 编写禁用 Provider 错误处理测试
    - **Property 6: Disabled Provider Error Handling**
    - **Validates: Requirements 2.5, 11.6**

- [x] 3. 实现 Model Router
  - [x] 3.1 创建 Model Router 核心逻辑
    - 创建 `app/services/providers/router.py`
    - 实现 `parse_model_id()` 方法解析 `provider/model` 格式
    - 实现默认 Provider 映射配置
    - 实现 `route_chat_completion()` 方法
    - _Requirements: 3.1, 3.2, 3.3, 3.5_
  - [x] 3.2 编写模型路由属性测试
    - **Property 3: Model Routing with Provider Prefix**
    - **Property 4: Model Routing Default Fallback**
    - **Validates: Requirements 3.1, 3.2, 3.3, 3.5**
  - [x] 3.3 实现未知模型错误处理
    - 返回可用模型列表
    - 返回标准化错误响应
    - _Requirements: 3.4_
  - [x] 3.4 编写未知模型错误测试
    - **Property 5: Unknown Model Error Handling**
    - **Validates: Requirements 3.4**

- [x] 4. Checkpoint - 核心基础设施验证
  - 确保所有属性测试通过
  - 验证 Provider 注册和路由逻辑
  - 如有问题请询问用户

- [x] 5. 重构 Grok Provider
  - [x] 5.1 将现有 GrokClient 封装为 GrokProvider
    - 创建 `app/services/providers/grok/provider.py`
    - 继承 `BaseProvider` 实现所有抽象方法
    - 定义 `GrokConfig` 配置类
    - 保持现有 token pool 管理逻辑
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6_
  - [x] 5.2 迁移 Grok 特有功能
    - 迁移图片上传功能
    - 迁移视频生成功能
    - 迁移 CF clearance 和 statsig 处理
    - _Requirements: 4.6_
  - [x] 5.3 编写 Grok Provider 集成测试
    - 测试现有功能保持不变
    - 测试 token pool 集成
    - _Requirements: 4.5_

- [x] 6. 实现 OpenAI Provider
  - [x] 6.1 创建 OpenAI Provider 实现
    - 创建 `app/services/providers/openai/provider.py`
    - 实现 `OpenAIConfig` 配置类
    - 实现 `chat_completion()` 直接透传
    - 实现 `validate_token()` 方法
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 5.6_
  - [x] 6.2 编写 OpenAI Provider 单元测试
    - 测试请求透传
    - 测试流式响应
    - _Requirements: 5.5_

- [x] 7. 实现 Claude Provider
  - [x] 7.1 创建 Claude Provider 实现
    - 创建 `app/services/providers/claude/provider.py`
    - 实现 `ClaudeConfig` 配置类
    - 实现 OpenAI → Anthropic 请求转换
    - 实现 Anthropic → OpenAI 响应转换
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6_
  - [x] 7.2 编写 Claude Provider 转换测试
    - 测试请求格式转换
    - 测试响应格式转换
    - _Requirements: 6.3, 6.4_

- [x] 8. 实现 Gemini Provider
  - [x] 8.1 创建 Gemini Provider 实现
    - 创建 `app/services/providers/gemini/provider.py`
    - 实现 `GeminiConfig` 配置类
    - 实现 OpenAI → Gemini 请求转换
    - 实现 Gemini → OpenAI 响应转换
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6_
  - [x] 8.2 编写 Gemini Provider 转换测试
    - 测试请求格式转换
    - 测试响应格式转换
    - _Requirements: 7.3, 7.4_

- [x] 9. Checkpoint - Provider 实现验证
  - 确保所有 Provider 测试通过
  - 验证各 Provider 可独立工作
  - 如有问题请询问用户


- [x] 10. 扩展配置存储
  - [x] 10.1 扩展配置文件结构
    - 修改 `app/core/config.py` 支持 `[providers]` 配置节
    - 实现 Provider 配置加载逻辑
    - 实现环境变量替换 `${ENV_VAR}` 语法
    - _Requirements: 8.1, 8.3, 8.5_
  - [x] 10.2 编写配置往返属性测试
    - **Property 7: Configuration Round-Trip**
    - **Property 8: Environment Variable Substitution**
    - **Validates: Requirements 8.1, 8.3, 8.5, 8.6**
  - [x] 10.3 实现配置验证和热重载
    - 验证必填字段
    - 实现配置变更监听
    - 自动禁用无效配置的 Provider
    - _Requirements: 8.2, 8.4_

- [x] 11. 扩展 Token 管理
  - [x] 11.1 扩展 Token 数据结构
    - 修改 `data/token.json` 结构支持多 Provider
    - 添加 Provider 字段到 Token 记录
    - _Requirements: 12.1, 12.4_
  - [x] 11.2 扩展 Token Manager
    - 修改 `app/services/grok/token.py` 为通用 Token Manager
    - 支持按 Provider 过滤 Token
    - 支持 Provider 特定的 Token 验证
    - _Requirements: 12.5, 12.6_
  - [x] 11.3 编写 Token 隔离属性测试
    - **Property 12: Token Pool Provider Isolation**
    - **Validates: Requirements 12.1, 12.2, 12.4**

- [x] 12. 更新 API 端点
  - [x] 12.1 更新 `/v1/models` 端点
    - 返回所有启用 Provider 的模型
    - 使用 `provider/model` 格式
    - 包含 capabilities 和 max_tokens
    - _Requirements: 3.6, 3.7_
  - [x] 12.2 编写 Models API 属性测试
    - **Property 11: Models List Format**
    - **Validates: Requirements 3.6, 3.7**
  - [x] 12.3 更新 `/v1/chat/completions` 端点
    - 集成 Model Router
    - 支持 `provider/model` 格式
    - 统一错误响应格式
    - _Requirements: 3.1, 3.2, 11.1_
  - [x] 12.4 添加 Provider 管理 API
    - `GET /admin/providers` - 列出所有 Provider
    - `GET /admin/providers/{name}/config` - 获取配置 schema
    - `PUT /admin/providers/{name}/config` - 更新配置
    - `POST /admin/providers/{name}/toggle` - 启用/禁用
    - _Requirements: 9.1, 9.5_

- [x] 13. Checkpoint - 后端 API 验证
  - 确保所有 API 测试通过
  - 验证模型路由正确工作
  - 如有问题请询问用户

- [x] 14. 前端 Provider 配置界面
  - [x] 14.1 创建 Provider 配置组件
    - 创建 `web/src/components/settings/ProviderSettingsCard.vue`
    - 实现基于 config_schema 的动态表单渲染
    - 实现启用/禁用开关
    - _Requirements: 9.1, 9.2, 9.5_
  - [x] 14.2 更新 Settings Store
    - 添加 `fetchProviders()` 方法
    - 添加 `fetchProviderConfigs()` 方法
    - 添加 `saveProviderConfig()` 方法
    - 添加 `toggleProvider()` 方法
    - _Requirements: 9.3, 9.4_
  - [x] 14.3 更新 SettingsView 页面
    - 集成 ProviderSettingsCard 组件
    - 动态渲染所有 Provider 配置
    - 显示 Provider 状态指示器
    - _Requirements: 9.6, 9.7_
  - [x] 14.4 编写前端配置组件测试
    - 测试动态表单渲染
    - 测试保存和验证
    - _Requirements: 9.2, 9.6_

- [x] 15. 前端模型选择器
  - [x] 15.1 创建 ModelSelector 组件
    - 创建 `web/src/components/chat/ModelSelector.vue`
    - 实现按 Provider 分组显示
    - 实现搜索过滤功能
    - 显示模型能力标签
    - _Requirements: 10.1, 10.2, 10.5, 10.6, 10.8_
  - [x] 15.2 更新 Chat Store
    - 修改 `fetchModels()` 使用新 API
    - 实现模型分组逻辑
    - 处理模型不可用情况
    - _Requirements: 10.3, 10.4, 10.7_
  - [x] 15.3 更新 ChatView 页面
    - 集成 ModelSelector 组件
    - 处理 Provider 禁用时的模型切换
    - _Requirements: 10.7_
  - [x] 15.4 编写模型选择器测试
    - 测试分组显示
    - 测试搜索过滤
    - _Requirements: 10.1, 10.8_

- [x] 16. 前端 Token 管理扩展
  - [x] 16.1 更新 Token 类型定义
    - 添加 `provider` 字段到 Token 类型
    - 更新 API 响应类型
    - _Requirements: 12.4_
  - [x] 16.2 更新 TokensView 页面
    - 添加 Provider 过滤器
    - 在表格中显示 Provider 列
    - 添加 Token 时选择 Provider
    - _Requirements: 12.1, 12.2, 12.3_
  - [x] 16.3 更新 TokenStats 组件
    - 按 Provider 显示统计
    - _Requirements: 12.3_

- [x] 17. Final Checkpoint - 完整功能验证
  - 确保所有测试通过
  - 验证前后端集成
  - 验证向后兼容性（现有 Grok 功能）
  - 如有问题请询问用户

## Notes

- 所有任务都必须执行，包括测试任务
- 每个 Checkpoint 用于验证阶段性成果
- 属性测试使用 Python `hypothesis` 库
- 前端测试使用 Vitest
- 保持现有 Grok 功能的向后兼容性是首要目标
