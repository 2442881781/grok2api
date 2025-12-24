# Grok2API Web Frontend

基于 Vue 3 + TypeScript + Vite 构建的 Grok2API 管理界面。

## 技术栈

- **Vue 3** - 使用 Composition API 和 `<script setup>` 语法
- **TypeScript** - 类型安全
- **Vite** - 快速开发和构建
- **Vue Router** - 客户端路由
- **Pinia** - 状态管理
- **Tailwind CSS** - 原子化 CSS 样式
- **Axios** - HTTP 客户端
- **Lucide Vue** - 图标库

## 项目结构

```
web/
├── public/              # 静态资源
├── src/
│   ├── api/            # API 服务层
│   ├── components/     # 通用组件
│   │   ├── layout/     # 布局组件
│   │   ├── tokens/     # Token 管理组件
│   │   └── ui/         # UI 基础组件
│   ├── composables/    # 组合式函数
│   ├── router/         # 路由配置
│   ├── stores/         # Pinia 状态管理
│   ├── types/          # TypeScript 类型定义
│   └── views/          # 页面视图
├── .env.development    # 开发环境配置
├── .env.production     # 生产环境配置
└── vite.config.ts      # Vite 配置
```

## 开发指南

### 环境要求

- Node.js >= 20.19 或 >= 22.12
- npm >= 9.0

### 安装依赖

```bash
cd web
npm install
```

### 开发模式

启动开发服务器（默认端口 5173）：

```bash
npm run dev
```

开发服务器会自动代理 API 请求到后端服务。

### 环境配置

开发环境 (`.env.development`)：
```env
VITE_API_BASE_URL=http://localhost:8000
```

生产环境 (`.env.production`)：
```env
VITE_API_BASE_URL=
```

> 生产环境中 `VITE_API_BASE_URL` 为空表示使用相对路径，适用于前后端同域部署。

### 代码检查

```bash
# ESLint 检查
npm run lint

# 类型检查
npm run type-check
```

### 运行测试

```bash
# 运行所有测试
npm run test

# 运行测试并生成覆盖率报告
npm run test:coverage

# 监听模式
npm run test:watch
```

## 生产构建

### 构建命令

```bash
npm run build
```

构建产物输出到 `dist/` 目录。

### 构建优化

Vite 配置已启用以下优化：

- **代码分割** - 自动分割 vendor 和业务代码
  - `vue-vendor` - Vue 核心库
  - `axios-vendor` - HTTP 客户端
  - `ui-vendor` - 图标库
  - 各视图按需加载
- **CSS 代码分割** - 按需加载样式
- **资源压缩** - 使用 esbuild 压缩
- **资源哈希** - 文件名包含内容哈希，支持长期缓存

### 预览构建结果

```bash
npm run preview
```

## 部署指南

### 方式一：与后端同域部署（推荐）

将构建产物部署到 FastAPI 后端的静态文件目录：

1. 构建前端：
   ```bash
   npm run build
   ```

2. 复制 `dist/` 目录内容到后端静态文件目录

3. 配置 FastAPI 提供静态文件服务

### 方式二：独立部署

使用 Nginx 或其他 Web 服务器独立部署：

#### Nginx 配置示例

```nginx
server {
    listen 80;
    server_name your-domain.com;
    root /path/to/dist;
    index index.html;

    # 处理 SPA 路由
    location / {
        try_files $uri $uri/ /index.html;
    }

    # API 代理
    location /api/ {
        proxy_pass http://backend-server:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }

    # 静态资源缓存
    location /assets/ {
        expires 1y;
        add_header Cache-Control "public, immutable";
    }
}
```

#### Docker 部署

可以使用 Docker 容器化部署：

```dockerfile
# 构建阶段
FROM node:20-alpine as build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

# 生产阶段
FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

### 方式三：CDN 部署

1. 构建前端
2. 上传 `dist/` 目录到 CDN
3. 配置 CDN 回源规则，将 API 请求代理到后端

## 功能模块

### 登录认证
- 管理员登录/登出
- 会话持久化（localStorage）
- 自动处理 401 未授权

### Token 管理
- Token 列表展示和统计
- 批量添加/删除 Token
- 内联编辑标签和备注
- 按类型/状态/标签筛选
- Token 有效性测试

### 系统配置
- 全局配置管理
- Grok API 配置
- 缓存管理

### Chat 测试
- 实时聊天测试
- 流式响应支持
- 模型选择

## 常见问题

### Q: 开发时 API 请求失败？
A: 确保后端服务已启动，并检查 `.env.development` 中的 API 地址配置。

### Q: 生产构建后路由刷新 404？
A: 需要配置 Web 服务器支持 SPA 路由，将所有路由请求重定向到 `index.html`。

### Q: 如何修改 API 地址？
A: 修改对应环境的 `.env` 文件中的 `VITE_API_BASE_URL` 变量。

## License

MIT
