/**
 * Vue Router 配置
 * Requirements: 2.1 - 认证路由守卫
 */

import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { requiresAuth: false }
  },
  {
    path: '/',
    redirect: '/credentials'
  },
  {
    path: '/credentials',
    name: 'credentials',
    component: () => import('@/views/CredentialsView.vue'),
    meta: { requiresAuth: true }
  },
  {
    path: '/apikeys',
    name: 'apikeys',
    component: () => import('@/views/ApiKeysView.vue'),
    meta: { requiresAuth: true }
  },
  {
    path: '/models',
    name: 'models',
    component: () => import('@/views/ModelsView.vue'),
    meta: { requiresAuth: true }
  },
  {
    path: '/settings',
    name: 'settings',
    component: () => import('@/views/SettingsView.vue'),
    meta: { requiresAuth: true }
  },
  {
    path: '/chat',
    name: 'chat',
    component: () => import('@/views/ChatView.vue'),
    meta: { requiresAuth: true }
  },
  {
    path: '/usage',
    name: 'usage',
    component: () => import('@/views/UsageView.vue'),
    meta: { requiresAuth: true }
  },
  {
    path: '/docs',
    name: 'docs',
    component: () => import('@/views/DocsView.vue'),
    meta: { requiresAuth: false }
  },
  // 兼容旧链接
  {
    path: '/manage',
    redirect: '/credentials'
  },
  {
    path: '/tokens',
    redirect: '/credentials'
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

/**
 * 路由守卫 - 检查认证状态
 * Requirements: 2.1 - WHEN a user visits the application without authentication
 *               THEN the Vue_App SHALL redirect to the login page
 */
router.beforeEach((to, _from, next) => {
  const authStore = useAuthStore()

  // 需要认证但未登录 -> 跳转登录页
  if (to.meta.requiresAuth && !authStore.isAuthenticated) {
    next('/login')
  }
  // 已登录访问登录页 -> 跳转到凭证管理页
  else if (to.path === '/login' && authStore.isAuthenticated) {
    next('/tokens')
  }
  // 其他情况正常放行
  else {
    next()
  }
})

export default router
