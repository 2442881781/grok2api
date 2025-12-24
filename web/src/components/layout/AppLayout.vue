<script setup lang="ts">
/**
 * AppLayout - 应用页面布局组件
 * Requirements: 6.1, 6.2 - 保持与现有设计一致的视觉风格，响应式设计
 */
import AppHeader from './AppHeader.vue'

defineProps<{
  /** 页面标题 */
  title?: string
  /** 是否显示页面标题 */
  showTitle?: boolean
}>()
</script>

<template>
  <div class="min-h-screen bg-background">
    <AppHeader />
    
    <main class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
      <!-- 页面标题 -->
      <div v-if="showTitle && title" class="mb-6">
        <h1 class="text-2xl font-semibold text-foreground">{{ title }}</h1>
      </div>
      
      <!-- 页面内容插槽 -->
      <slot />
    </main>
  </div>
</template>
