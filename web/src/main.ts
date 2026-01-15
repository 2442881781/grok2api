/**
 * Vue 应用入口
 * Requirements: 1.3 - Vue Router for client-side routing
 * Requirements: 1.4 - Pinia for state management
 */

import { createApp } from 'vue'
import { createPinia } from 'pinia'
import piniaPluginPersistedstate from 'pinia-plugin-persistedstate'
import router from './router'
import App from './App.vue'
import './style.css'

const app = createApp(App)

// 注册 Pinia 状态管理（带持久化插件）
const pinia = createPinia()
pinia.use(piniaPluginPersistedstate)
app.use(pinia)

// 注册 Vue Router
app.use(router)

app.mount('#app')
