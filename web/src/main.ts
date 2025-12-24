/**
 * Vue 应用入口
 * Requirements: 1.3 - Vue Router for client-side routing
 * Requirements: 1.4 - Pinia for state management
 */

import { createApp } from 'vue'
import { createPinia } from 'pinia'
import router from './router'
import App from './App.vue'
import './style.css'

const app = createApp(App)

// 注册 Pinia 状态管理
app.use(createPinia())

// 注册 Vue Router
app.use(router)

app.mount('#app')
