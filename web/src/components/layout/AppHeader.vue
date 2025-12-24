<script setup lang="ts">
/**
 * AppHeader - 应用导航栏组件
 * 与原始 HTML 保持一致的样式
 * Requirements: 6.1, 6.2 - 保持与现有设计一致的视觉风格，响应式设计
 */
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { MessageSquare, LogOut, Database } from 'lucide-vue-next'
import { ref, computed, onMounted } from 'vue'
import api from '@/api'

const router = useRouter()
const authStore = useAuthStore()

const storageMode = ref('FILE')

// 存储模式配置
const modeConfig = computed(() => {
  const configs: Record<string, { classes: string; tooltip: string }> = {
    REDIS: {
      classes: 'bg-purple-50 text-purple-700 border-purple-200',
      tooltip: 'Redis缓存模式 - 高速内存存储，数据持久化且读写性能极佳'
    },
    FILE: {
      classes: 'bg-green-50 text-green-700 border-green-200',
      tooltip: '文件存储模式 - 本地文件存储，读写速度快'
    }
  }
  return configs[storageMode.value] || configs.FILE
})

onMounted(async () => {
  try {
    const response = await api.get('/api/storage/mode')
    if (response.data.success) {
      storageMode.value = response.data.data.mode?.toUpperCase() || 'FILE'
    }
  } catch {
    storageMode.value = 'FILE'
  }
})

function handleLogout() {
  authStore.logout()
  router.push('/login')
}

function openFeedback() {
  window.open('https://github.com/chenyme/grok2api/issues', '_blank')
}
</script>

<template>
  <header class="sticky top-0 z-50 w-full border-b border-border/40 bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60">
    <div class="mx-auto flex h-14 max-w-7xl items-center px-6">
      <div class="mr-4 flex items-baseline gap-3">
        <span class="font-bold text-xl">Grok2API</span>
        <span class="text-xs text-gray-400">by @Chenyme</span>
      </div>
      <div class="flex flex-1 items-center justify-end">
        <div class="flex items-center gap-2">
          <!-- Storage Mode Badge -->
          <div class="relative group">
            <span 
              class="inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium border cursor-help"
              :class="modeConfig.classes"
            >
              <Database class="h-3 w-3 mr-1" />
              <span>{{ storageMode }}</span>
            </span>
            <div class="absolute top-full left-1/2 -translate-x-1/2 mt-2 px-3 py-2 bg-foreground text-background text-xs rounded-md opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all whitespace-nowrap z-[100] shadow-lg">
              {{ modeConfig.tooltip }}
              <div class="absolute bottom-full left-1/2 -translate-x-1/2 border-[6px] border-transparent border-b-foreground"></div>
            </div>
          </div>
          
          <nav class="flex items-center gap-1">
            <button
              @click="openFeedback"
              class="inline-flex items-center justify-center text-xs transition-colors hover:bg-accent hover:text-accent-foreground h-7 px-2.5 gap-1 rounded"
            >
              <MessageSquare class="h-3.5 w-3.5" />
              反馈
            </button>
            <button
              @click="handleLogout"
              class="inline-flex items-center justify-center text-xs transition-colors hover:bg-accent hover:text-accent-foreground h-7 px-2.5 gap-1 rounded"
            >
              <LogOut class="h-3.5 w-3.5" />
              退出
            </button>
          </nav>
        </div>
      </div>
    </div>
  </header>
</template>
