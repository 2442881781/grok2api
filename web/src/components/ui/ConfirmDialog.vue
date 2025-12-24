<script setup lang="ts">
/**
 * ConfirmDialog - 确认对话框组件
 * Requirements: 3.3, 3.4 - 用于确认删除等危险操作
 */
import { useConfirm } from '@/composables/useConfirm'
import Modal from './Modal.vue'
import Button from './Button.vue'

const { state, handleConfirm, handleCancel } = useConfirm()
</script>

<template>
  <Modal
    v-model="state.isOpen"
    :title="state.title"
    :close-on-overlay="false"
    width="sm"
    @close="handleCancel"
  >
    <p class="text-sm text-muted-foreground">{{ state.message }}</p>

    <template #footer>
      <Button variant="outline" @click="handleCancel">
        {{ state.cancelText }}
      </Button>
      <Button :variant="state.confirmVariant" @click="handleConfirm">
        {{ state.confirmText }}
      </Button>
    </template>
  </Modal>
</template>
