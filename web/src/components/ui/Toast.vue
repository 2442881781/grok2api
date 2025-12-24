<script setup lang="ts">
/**
 * Toast - Toast 通知组件
 * Requirements: 6.4 - 显示 toast 通知用于成功和错误消息
 */
import { useToast, type ToastType } from '@/composables/useToast'
import { CheckCircle, XCircle, AlertTriangle, Info, X } from 'lucide-vue-next'
import { computed } from 'vue'

const { toasts, remove } = useToast()

const iconMap = {
  success: CheckCircle,
  error: XCircle,
  warning: AlertTriangle,
  info: Info
}

const colorMap: Record<ToastType, string> = {
  success: 'bg-green-50 border-green-200 text-green-800',
  error: 'bg-red-50 border-red-200 text-red-800',
  warning: 'bg-yellow-50 border-yellow-200 text-yellow-800',
  info: 'bg-blue-50 border-blue-200 text-blue-800'
}

const iconColorMap: Record<ToastType, string> = {
  success: 'text-green-500',
  error: 'text-red-500',
  warning: 'text-yellow-500',
  info: 'text-blue-500'
}

function getIcon(type: ToastType) {
  return iconMap[type]
}

function getColorClass(type: ToastType) {
  return colorMap[type]
}

function getIconColorClass(type: ToastType) {
  return iconColorMap[type]
}

const hasToasts = computed(() => toasts.value.length > 0)
</script>

<template>
  <Teleport to="body">
    <div
      v-if="hasToasts"
      class="fixed top-4 right-4 z-[100] flex flex-col gap-2 max-w-sm w-full pointer-events-none"
    >
      <TransitionGroup name="toast">
        <div
          v-for="toast in toasts"
          :key="toast.id"
          :class="[
            'flex items-start gap-3 p-4 rounded-lg border shadow-lg pointer-events-auto',
            getColorClass(toast.type)
          ]"
        >
          <component
            :is="getIcon(toast.type)"
            :class="['w-5 h-5 flex-shrink-0 mt-0.5', getIconColorClass(toast.type)]"
          />
          <p class="flex-1 text-sm font-medium">{{ toast.message }}</p>
          <button
            @click="remove(toast.id)"
            class="flex-shrink-0 p-1 rounded hover:bg-black/5 transition-colors"
          >
            <X class="w-4 h-4" />
          </button>
        </div>
      </TransitionGroup>
    </div>
  </Teleport>
</template>

<style scoped>
.toast-enter-active {
  transition: all 0.3s ease-out;
}

.toast-leave-active {
  transition: all 0.2s ease-in;
}

.toast-enter-from {
  opacity: 0;
  transform: translateX(100%);
}

.toast-leave-to {
  opacity: 0;
  transform: translateX(100%);
}

.toast-move {
  transition: transform 0.3s ease;
}
</style>
