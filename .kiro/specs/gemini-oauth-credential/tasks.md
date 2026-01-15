# Implementation Plan: Gemini OAuth Credential

## Overview

本实现计划将 Gemini OAuth 凭证功能分解为可执行的编码任务。采用增量开发方式，每个任务都建立在前一个任务的基础上，确保功能逐步完善。

## Tasks

- [x] 1. 创建 OAuth 服务核心模块
  - [x] 1.1 创建 GeminiOAuthService 类和配置数据类
    - 创建 `app/services/oauth/__init__.py`
    - 创建 `app/services/oauth/gemini.py`
    - 实现 OAuthConfig, OAuthState, TokenInfo 数据类
    - 实现 PKCE code_verifier 和 code_challenge 生成
    - 实现 generate_auth_url() 方法
    - _Requirements: 1.1, 7.2_
  - [x] 1.2 编写 OAuth URL 生成属性测试
    - **Property 1: OAuth URL Generation Contains Required Parameters**
    - **Validates: Requirements 1.1, 7.2**
  - [x] 1.3 实现 OAuth 回调处理和 Token 交换
    - 实现 handle_callback() 方法
    - 实现 state 验证逻辑
    - 实现与 Google OAuth 服务器的 Token 交换
    - _Requirements: 1.2, 1.3, 7.3_
  - [x] 1.4 编写 State 验证属性测试
    - **Property 14: State Parameter Validation**
    - **Validates: Requirements 7.3**

- [x] 2. 实现 Token 刷新功能
  - [x] 2.1 实现 refresh_token() 方法
    - 在 GeminiOAuthService 中添加 Token 刷新逻辑
    - 处理刷新失败的错误类型
    - _Requirements: 2.2, 2.3_
  - [x] 2.2 创建 TokenCacheService 类
    - 创建 `app/services/oauth/token_cache.py`
    - 实现内存缓存结构
    - 实现 get_token(), set_token(), remove_token() 方法
    - _Requirements: 3.4, 3.5_
  - [x] 2.3 编写 Token 缓存属性测试
    - **Property 6: API Call Uses Cached Token**
    - **Property 7: Missing Cache Triggers Refresh**
    - **Validates: Requirements 3.4, 3.5**
  - [x] 2.4 实现后台自动刷新任务
    - 实现 _refresh_loop() 后台任务
    - 实现过期检测逻辑（5分钟阈值）
    - 实现指数退避重试
    - _Requirements: 2.1, 2.2, 2.4_
  - [x] 2.5 编写 Token 刷新属性测试
    - **Property 3: Token Expiration Triggers Refresh**
    - **Property 4: Token Cache Update After Refresh**
    - **Property 5: Credential Status After Refresh Failures**
    - **Validates: Requirements 2.2, 2.3, 2.5**

- [x] 3. Checkpoint - 确保后端核心服务测试通过
  - 运行所有属性测试和单元测试
  - 确保 OAuth 服务和 Token 缓存服务正常工作

- [x] 4. 扩展凭证存储层
  - [x] 4.1 扩展 CredentialType 支持 oauth 类型
    - 更新 `app/core/credential_storage.py` 中的类型定义
    - 确保 OAuth 凭证可以正确存储和检索
    - _Requirements: 3.1_
  - [x] 4.2 编写凭证存储属性测试
    - **Property 2: OAuth Credential Storage Round-Trip**
    - **Validates: Requirements 1.4, 1.6, 3.1**
  - [x] 4.3 实现凭证删除时清理缓存
    - 在删除凭证时同步清理 TokenCache
    - _Requirements: 4.4_
  - [x] 4.4 编写凭证删除属性测试
    - **Property 9: Credential Deletion Removes Cache**
    - **Validates: Requirements 4.4**

- [x] 5. 创建 OAuth API 路由
  - [x] 5.1 创建 OAuth API Router
    - 创建 `app/api/oauth.py`
    - 实现 POST /api/oauth/gemini/start 端点
    - 实现 GET /api/oauth/gemini/callback 端点
    - 实现 POST /api/oauth/gemini/refresh/{credential_key} 端点
    - _Requirements: 1.1, 1.2, 1.3, 4.3_
  - [x] 5.2 注册路由到主应用
    - 在 `main.py` 中注册 OAuth 路由
    - 添加 OAuth 配置加载逻辑
    - _Requirements: 6.1, 6.2_
  - [x] 5.3 实现配置验证
    - 启动时验证 OAuth 配置
    - 缺失配置时记录警告日志
    - _Requirements: 6.4_

- [x] 6. Checkpoint - 确保后端 API 测试通过
  - 测试 OAuth 启动和回调端点
  - 测试手动刷新端点

- [x] 7. 扩展前端类型定义
  - [x] 7.1 更新 TypeScript 类型定义
    - 更新 `web/src/types/credential.ts`
    - 添加 'oauth' 到 CredentialType
    - 添加 OAuthCredentialInfo 接口
    - _Requirements: 3.1, 4.2_
  - [x] 7.2 编写 Token 状态计算属性测试
    - **Property 8: Token Status Computation**
    - **Validates: Requirements 4.2**

- [x] 8. 创建 OAuth 登录组件
  - [x] 8.1 创建 GeminiOAuthForm 组件
    - 创建 `web/src/components/credentials/GeminiOAuthForm.vue`
    - 实现 OAuth 登录按钮和流程状态显示
    - 实现弹窗打开和回调监听
    - _Requirements: 1.1, 1.5_
  - [x] 8.2 扩展 AddCredentialModal 组件
    - 添加 Gemini 凭证类型选择（API Key / OAuth）
    - 根据选择显示不同的表单
    - 处理 OAuth 配置缺失时隐藏选项
    - _Requirements: 3.2, 6.3_
  - [x] 8.3 编写配置缺失隐藏属性测试
    - **Property 13: Missing Config Hides OAuth Option**
    - **Validates: Requirements 6.3**

- [x] 9. 扩展凭证表格显示
  - [x] 9.1 更新 CredentialTable 组件
    - 显示 OAuth 凭证的 Google 邮箱
    - 显示 Token 过期状态
    - 添加手动刷新按钮
    - _Requirements: 4.1, 4.2, 4.3_
  - [x] 9.2 扩展 CredentialFilters 组件
    - 添加凭证类型筛选选项
    - _Requirements: 4.5_
  - [x] 9.3 编写凭证类型筛选属性测试
    - **Property 10: Credential Type Filtering**
    - **Validates: Requirements 4.5**

- [x] 10. 扩展统计显示
  - [x] 10.1 更新 CredentialStats 组件
    - 分别显示 OAuth 和 API Key 凭证数量
    - _Requirements: 5.4_
  - [x] 10.2 编写统计计数属性测试
    - **Property 12: Stats Count By Type**
    - **Validates: Requirements 5.4**

- [x] 11. 实现健康检查功能
  - [x] 11.1 实现后端健康检查 API
    - 添加 POST /api/credentials/health-check 端点
    - 实现测试 API 调用逻辑
    - _Requirements: 5.3_
  - [x] 11.2 实现连续失败追踪
    - 在 TokenCacheService 中追踪失败次数
    - 连续 3 次失败后更新凭证状态
    - _Requirements: 5.1, 5.2_
  - [x] 11.3 编写连续失败追踪属性测试
    - **Property 11: Consecutive Failure Tracking**
    - **Validates: Requirements 5.1, 5.2**

- [x] 12. 实现日志脱敏
  - [x] 12.1 实现 Token 脱敏工具函数
    - 创建 mask_token() 工具函数
    - 在所有日志输出中使用
    - _Requirements: 7.4_
  - [x] 12.2 编写日志脱敏属性测试
    - **Property 15: Token Masking in Logs**
    - **Validates: Requirements 7.4**

- [x] 13. Final Checkpoint - 确保所有测试通过
  - 运行完整测试套件
  - 验证所有属性测试通过
  - 确保前后端集成正常

- [x] 14. 凭证测试功能重构（使用 Provider 设计模式）
  - [x] 14.1 在 BaseProvider 中添加 test_credential 方法
    - 添加默认实现，使用 validate_token 进行简单验证
    - 返回详细的测试结果（success, message, data）
    - _Requirements: 设计模式优化_
  - [x] 14.2 在 GrokProvider 中实现 test_credential 方法
    - 实现 SSO 凭证测试逻辑
    - 返回剩余配额、限流状态等详细信息
    - _Requirements: 设计模式优化_
  - [x] 14.3 在 GeminiProvider 中实现 test_credential 方法
    - 支持 API Key 和 OAuth 两种凭证类型
    - OAuth 凭证通过刷新 token 验证
    - _Requirements: 设计模式优化_
  - [x] 14.4 重构 test_credential API 端点
    - 使用 Provider Registry 委托测试
    - 保留 fallback 逻辑确保向后兼容
    - _Requirements: 设计模式优化_

## Notes

- 所有任务（包括测试任务）都是必需的，确保完整的测试覆盖
- 每个任务都引用了具体的需求，确保可追溯性
- Checkpoint 任务用于验证阶段性成果
- 属性测试验证通用正确性属性，使用 Hypothesis 库

