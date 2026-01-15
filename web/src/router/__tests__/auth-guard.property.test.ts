/**
 * Property Test: Authentication Guard Routing
 * Feature: vue-web-frontend, Property 1: Authentication Guard Routing
 * Validates: Requirements 2.1
 *
 * For any protected route and any unauthenticated state (no token in store),
 * navigating to that route SHALL result in a redirect to the login page.
 */

import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import fc from 'fast-check'
import { createPinia, setActivePinia } from 'pinia'
import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

// Define routes matching the actual router configuration
const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: { template: '<div>Login</div>' },
    meta: { requiresAuth: false }
  },
  {
    path: '/',
    redirect: '/credentials'
  },
  {
    path: '/credentials',
    name: 'credentials',
    component: { template: '<div>Credentials</div>' },
    meta: { requiresAuth: true }
  },
  {
    path: '/settings',
    name: 'settings',
    component: { template: '<div>Settings</div>' },
    meta: { requiresAuth: true }
  },
  {
    path: '/chat',
    name: 'chat',
    component: { template: '<div>Chat</div>' },
    meta: { requiresAuth: true }
  }
]

// Protected routes that require authentication
const protectedRoutes = ['/credentials', '/settings', '/chat']

// Create router with auth guard
function createTestRouter() {
  const router = createRouter({
    history: createWebHistory(),
    routes
  })

  router.beforeEach((to, _from, next) => {
    const authStore = useAuthStore()

    if (to.meta.requiresAuth && !authStore.isAuthenticated) {
      next('/login')
    } else if (to.path === '/login' && authStore.isAuthenticated) {
      next('/credentials')
    } else {
      next()
    }
  })

  return router
}

describe('Property 1: Authentication Guard Routing', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  afterEach(() => {
    localStorage.clear()
  })

  /**
   * Property: For any protected route, unauthenticated users should be redirected to login
   */
  it('should redirect unauthenticated users from protected routes to login', async () => {
    await fc.assert(
      fc.asyncProperty(
        // Generate one of the protected routes
        fc.constantFrom(...protectedRoutes),
        async (protectedRoute) => {
          // Setup fresh Pinia and ensure no authentication
          setActivePinia(createPinia())
          const authStore = useAuthStore()
          authStore.logout() // Ensure unauthenticated state

          // Create router and navigate
          const router = createTestRouter()
          await router.push(protectedRoute)
          await router.isReady()

          // Should be redirected to login
          expect(router.currentRoute.value.path).toBe('/login')

          return true
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: For any protected route, authenticated users should access the route
   */
  it('should allow authenticated users to access protected routes', async () => {
    await fc.assert(
      fc.asyncProperty(
        // Generate one of the protected routes
        fc.constantFrom(...protectedRoutes),
        // Generate a valid token
        fc.string({ minLength: 1, maxLength: 100 }).filter(s => s.trim().length > 0),
        async (protectedRoute, token) => {
          // Setup fresh Pinia with authentication
          setActivePinia(createPinia())
          const authStore = useAuthStore()
          authStore.setToken(token)

          // Create router and navigate
          const router = createTestRouter()
          await router.push(protectedRoute)
          await router.isReady()

          // Should be on the protected route
          expect(router.currentRoute.value.path).toBe(protectedRoute)

          return true
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Authenticated users visiting login should be redirected to credentials
   */
  it('should redirect authenticated users from login to credentials', async () => {
    await fc.assert(
      fc.asyncProperty(
        // Generate a valid token
        fc.string({ minLength: 1, maxLength: 100 }).filter(s => s.trim().length > 0),
        async (token) => {
          // Setup fresh Pinia with authentication
          setActivePinia(createPinia())
          const authStore = useAuthStore()
          authStore.setToken(token)

          // Create router and navigate to login
          const router = createTestRouter()
          await router.push('/login')
          await router.isReady()

          // Should be redirected to credentials
          expect(router.currentRoute.value.path).toBe('/credentials')

          return true
        }
      ),
      { numRuns: 100 }
    )
  })

  /**
   * Property: Unauthenticated users can access login page
   */
  it('should allow unauthenticated users to access login page', async () => {
    // This is a simple case, run fewer iterations
    await fc.assert(
      fc.asyncProperty(
        fc.constant(null), // No token needed
        async () => {
          // Setup fresh Pinia without authentication
          setActivePinia(createPinia())
          const authStore = useAuthStore()
          authStore.logout()

          // Create router and navigate to login
          const router = createTestRouter()
          await router.push('/login')
          await router.isReady()

          // Should stay on login
          expect(router.currentRoute.value.path).toBe('/login')

          return true
        }
      ),
      { numRuns: 100 }
    )
  })
})
