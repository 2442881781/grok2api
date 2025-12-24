<script setup lang="ts">
/**
 * App - 应用根组件
 * Requirements: 1.3 - Vue Router for client-side routing
 * Requirements: 1.4 - Pinia for state management
 */
import { RouterView } from 'vue-router'
import Toast from '@/components/ui/Toast.vue'
import ConfirmDialog from '@/components/ui/ConfirmDialog.vue'
</script>

<template>
  <!-- 路由视图 -->
  <RouterView />
  
  <!-- 全局 Toast 通知 -->
  <Toast />
  
  <!-- 全局确认对话框 -->
  <ConfirmDialog />
</template>
