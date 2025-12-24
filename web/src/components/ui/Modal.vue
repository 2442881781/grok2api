<script setup lang="ts">
/**
 * Modal - 模态对话框组件
 * Requirements: 3.3, 3.4 - 用于添加 Token 弹窗和确认删除对话框
 */
import { watch, onMounted, onUnmounted } from 'vue'
import { X } from 'lucide-vue-next'

export interface ModalProps {
  /** 对话框标题 */
  title?: string
  /** 对话框描述 */
  description?: string
  /** 是否显示关闭按钮 */
  showClose?: boolean
  /** 点击遮罩是否关闭 */
  closeOnOverlay?: boolean
  /** 按 ESC 是否关闭 */
  closeOnEsc?: boolean
  /** 对话框宽度 */
  width?: 'sm' | 'md' | 'lg' | 'xl' | 'full'
}

const props = withDefaults(defineProps<ModalProps>(), {
  showClose: true,
  closeOnOverlay: true,
  closeOnEsc: true,
  width: 'md'
})

const modelValue = defineModel<boolean>({ default: false })

const emit = defineEmits<{
  close: []
}>()

const widthClasses = {
  sm: 'max-w-sm',
  md: 'max-w-md',
  lg: 'max-w-lg',
  xl: 'max-w-xl',
  full: 'max-w-4xl'
}

function close() {
  modelValue.value = false
  emit('close')
}

function handleOverlayClick() {
  if (props.closeOnOverlay) {
    close()
  }
}

function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && props.closeOnEsc && modelValue.value) {
    close()
  }
}

// 监听 ESC 键
onMounted(() => {
  document.addEventListener('keydown', handleKeydown)
})

onUnmounted(() => {
  document.removeEventListener('keydown', handleKeydown)
})

// 控制 body 滚动
watch(modelValue, (isOpen) => {
  if (isOpen) {
    document.body.style.overflow = 'hidden'
  } else {
    document.body.style.overflow = ''
  }
})
</script>

<template>
  <Teleport to="body">
    <Transition name="modal">
      <div
        v-if="modelValue"
        class="fixed inset-0 z-50 flex items-center justify-center"
      >
        <!-- Overlay -->
        <div
          class="fixed inset-0 bg-black/50 backdrop-blur-sm"
          @click="handleOverlayClick"
        />

        <!-- Dialog -->
        <div
          :class="[
            'relative z-10 w-full mx-4 bg-background rounded-lg shadow-lg border border-border',
            widthClasses[width]
          ]"
          @click.stop
        >
          <!-- Header -->
          <div v-if="title || description || showClose" class="flex items-start justify-between p-6 pb-0">
            <div v-if="title || description" class="flex-1">
              <h2 v-if="title" class="text-lg font-semibold text-foreground">
                {{ title }}
              </h2>
              <p v-if="description" class="mt-1 text-sm text-muted-foreground">
                {{ description }}
              </p>
            </div>
            <button
              v-if="showClose"
              @click="close"
              class="p-1 rounded-md text-muted-foreground hover:bg-accent hover:text-accent-foreground transition-colors"
            >
              <X class="w-5 h-5" />
            </button>
          </div>

          <!-- Content -->
          <div class="p-6">
            <slot />
          </div>

          <!-- Footer -->
          <div v-if="$slots.footer" class="flex items-center justify-end gap-2 p-6 pt-0">
            <slot name="footer" />
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.modal-enter-active,
.modal-leave-active {
  transition: opacity 0.2s ease;
}

.modal-enter-from,
.modal-leave-to {
  opacity: 0;
}

.modal-enter-active > div:last-child,
.modal-leave-active > div:last-child {
  transition: transform 0.2s ease, opacity 0.2s ease;
}

.modal-enter-from > div:last-child,
.modal-leave-to > div:last-child {
  transform: scale(0.95);
  opacity: 0;
}
</style>
