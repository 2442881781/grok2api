# Implementation Plan: Vue Web Frontend

## Overview

本实现计划将 Vue Web 前端项目分解为可执行的编码任务，按照依赖关系排序，确保每个任务都能增量构建在前一个任务之上。

## Tasks

- [x] 1. 项目初始化与基础配置
  - [x] 1.1 创建 Vue 3 + TypeScript + Vite 项目
    - 使用 `npm create vite@latest web -- --template vue-ts` 初始化项目
    - 配置 vite.config.ts 添加路径别名 `@`
    - 配置 tsconfig.json 支持路径别名
    - _Requirements: 1.1, 1.2_

  - [x] 1.2 安装和配置核心依赖
    - 安装 vue-router, pinia, axios, tailwindcss
    - 配置 tailwind.config.js 使用 shadcn/ui 风格的颜色变量
    - 创建 src/style.css 引入 Tailwind 指令
    - _Requirements: 1.3, 1.4, 1.5, 1.6_

  - [x] 1.3 配置 ESLint 和 Prettier
    - 安装 eslint, prettier, @typescript-eslint 相关包
    - 创建 .eslintrc.cjs 和 .prettierrc 配置文件
    - _Requirements: 1.7_

  - [x] 1.4 创建环境配置文件
    - 创建 .env.development 配置开发环境 API 地址
    - 创建 .env.production 配置生产环境 API 地址
    - _Requirements: 8.2_

- [x] 2. 类型定义与 API 层
  - [x] 2.1 创建 TypeScript 类型定义
    - 创建 src/types/token.ts 定义 Token 相关类型
    - 创建 src/types/settings.ts 定义配置相关类型
    - 创建 src/types/api.ts 定义 API 响应类型
    - _Requirements: 7.1_

  - [x] 2.2 创建 Axios 实例和拦截器
    - 创建 src/api/index.ts 配置 Axios 实例
    - 实现请求拦截器添加 Authorization 头
    - 实现响应拦截器处理 401 错误
    - _Requirements: 1.6, 7.2, 7.3, 7.4_

  - [x] 2.3 编写请求拦截器属性测试
    - **Property 3: Request Authorization Header Injection**
    - **Validates: Requirements 1.6, 7.2**

  - [x] 2.4 编写响应拦截器属性测试
    - **Property 4: Unauthorized Response Handling**
    - **Validates: Requirements 2.5, 7.3**

  - [x] 2.5 创建 API 服务模块
    - 创建 src/api/auth.ts 实现登录/登出 API
    - 创建 src/api/tokens.ts 实现 Token 管理 API
    - 创建 src/api/settings.ts 实现配置管理 API
    - 创建 src/api/chat.ts 实现 Chat API
    - _Requirements: 7.1_

- [x] 3. 状态管理
  - [x] 3.1 创建 Auth Store
    - 创建 src/stores/auth.ts
    - 实现 token 状态、login、logout 方法
    - 实现 localStorage 持久化
    - _Requirements: 2.2, 2.4, 2.6_

  - [x] 3.2 编写会话持久化属性测试
    - **Property 2: Session Persistence Round Trip**
    - **Validates: Requirements 2.6**

  - [x] 3.3 创建 Tokens Store
    - 创建 src/stores/tokens.ts
    - 实现 tokens 列表、stats、filters 状态
    - 实现 fetchTokens、addTokens、deleteTokens 等方法
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.7_

  - [x] 3.4 编写 Token 过滤属性测试
    - **Property 5: Token Filtering Consistency**
    - **Validates: Requirements 3.7**

  - [x] 3.5 创建 Settings Store
    - 创建 src/stores/settings.ts
    - 实现 global、grok、cache 状态
    - 实现 fetchSettings、saveSettings、clearCache 方法
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6_

- [x] 4. 路由配置
  - [x] 4.1 创建路由配置
    - 创建 src/router/index.ts
    - 配置 /login, /tokens, /settings, /chat 路由
    - 实现路由守卫检查认证状态
    - _Requirements: 2.1_

  - [x] 4.2 编写认证守卫属性测试
    - **Property 1: Authentication Guard Routing**
    - **Validates: Requirements 2.1**

- [x] 5. Checkpoint - 基础架构验证
  - 确保所有测试通过，如有问题请询问用户

- [x] 6. 通用组件开发
  - [x] 6.1 创建布局组件
    - 创建 src/components/layout/AppHeader.vue 导航栏
    - 创建 src/components/layout/AppLayout.vue 页面布局
    - _Requirements: 6.1, 6.2_

  - [x] 6.2 创建 UI 基础组件
    - 创建 src/components/ui/Button.vue
    - 创建 src/components/ui/Input.vue
    - 创建 src/components/ui/Select.vue
    - 创建 src/components/ui/Card.vue
    - _Requirements: 6.1_

  - [x] 6.3 创建 Toast 通知组件
    - 创建 src/components/ui/Toast.vue
    - 创建 src/composables/useToast.ts
    - _Requirements: 6.4_

  - [x] 6.4 创建 Modal 对话框组件
    - 创建 src/components/ui/Modal.vue
    - 创建 src/composables/useConfirm.ts
    - _Requirements: 3.3, 3.4_

- [x] 7. 登录页面
  - [x] 7.1 创建登录视图
    - 创建 src/views/LoginView.vue
    - 实现登录表单和验证
    - 实现登录成功跳转和错误提示
    - _Requirements: 2.2, 2.3, 6.3, 6.6_

  - [x] 7.2 编写登录组件单元测试
    - 测试表单验证
    - 测试登录成功/失败流程
    - _Requirements: 2.2, 2.3_

- [x] 8. Token 管理页面
  - [x] 8.1 创建 Token 统计卡片组件
    - 创建 src/components/tokens/TokenStats.vue
    - 显示 total, active, unused, limited, expired 统计
    - _Requirements: 3.1_

  - [x] 8.2 创建 Token 筛选组件
    - 创建 src/components/tokens/TokenFilters.vue
    - 实现类型、状态、标签筛选
    - _Requirements: 3.7_

  - [x] 8.3 创建 Token 表格组件
    - 创建 src/components/tokens/TokenTable.vue
    - 实现表格展示、选择、内联编辑
    - _Requirements: 3.2, 3.5, 3.6_

  - [x] 8.4 创建添加 Token 弹窗
    - 创建 src/components/tokens/AddTokenModal.vue
    - 实现批量添加 Token 功能
    - _Requirements: 3.3_

  - [x] 8.5 创建 Token 管理视图
    - 创建 src/views/TokensView.vue
    - 整合统计、筛选、表格、弹窗组件
    - 实现刷新、删除、测试功能
    - _Requirements: 3.1, 3.2, 3.4, 3.8, 3.9_

  - [x] 8.6 编写 Token 管理组件测试
    - 测试表格渲染
    - 测试筛选功能
    - _Requirements: 3.2, 3.7_

- [x] 9. 配置管理页面
  - [x] 9.1 创建配置管理视图
    - 创建 src/views/SettingsView.vue
    - 实现全局配置表单
    - 实现 Grok 配置表单
    - 实现缓存管理功能
    - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6_

  - [x] 9.2 编写配置管理组件测试
    - 测试表单渲染
    - 测试保存功能
    - _Requirements: 4.4_

- [x] 10. Chat 测试页面
  - [x] 10.1 创建 Chat Store
    - 创建 src/stores/chat.ts
    - 实现 messages、model 状态
    - 实现 sendMessage、clearMessages 方法
    - _Requirements: 5.2, 5.3, 5.4, 5.5_

  - [x] 10.2 编写聊天历史属性测试
    - **Property 6: Chat History Accumulation**
    - **Validates: Requirements 5.4**

  - [x] 10.3 创建 Chat 视图
    - 创建 src/views/ChatView.vue
    - 实现聊天界面和消息列表
    - 实现流式响应处理
    - 实现模型选择和清空功能
    - _Requirements: 5.1, 5.2, 5.3, 5.5_

  - [x] 10.4 编写 Chat 组件测试
    - 测试消息发送
    - 测试清空功能
    - _Requirements: 5.2, 5.5_

- [x] 11. Checkpoint - 功能完整性验证
  - 确保所有测试通过，如有问题请询问用户

- [x] 12. 应用入口与整合
  - [x] 12.1 配置应用入口
    - 更新 src/main.ts 注册 Pinia、Router
    - 更新 src/App.vue 添加路由视图
    - _Requirements: 1.3, 1.4_

  - [x] 12.2 添加全局样式和图标
    - 安装 lucide-vue-next 图标库
    - 更新 src/style.css 添加全局样式
    - 复制 favicon.png 到 public 目录
    - _Requirements: 6.1, 6.5_

- [x] 13. 构建与优化
  - [x] 13.1 配置生产构建
    - 更新 vite.config.ts 配置代码分割
    - 验证 npm run build 输出
    - _Requirements: 8.1, 8.3_

  - [x] 13.2 创建部署文档
    - 在 web/README.md 中添加开发和部署说明
    - _Requirements: 8.4_

- [x] 14. Final Checkpoint - 完整测试
  - 运行所有测试确保通过
  - 验证开发服务器和生产构建
  - 如有问题请询问用户

## Notes

- 所有任务都必须完成，包括测试任务
- 每个任务都引用了具体的需求条款以确保可追溯性
- 属性测试使用 fast-check 库，每个属性至少运行 100 次迭代
- Checkpoint 任务用于阶段性验证，确保增量开发的稳定性
