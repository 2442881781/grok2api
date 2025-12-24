<script setup lang="ts">
/**
 * Card - 卡片组件
 * Requirements: 6.1 - 保持与现有设计一致的视觉风格 (shadcn/ui style)
 */

export interface CardProps {
  /** 卡片标题 */
  title?: string
  /** 卡片描述 */
  description?: string
  /** 是否有内边距 */
  padding?: boolean
}

withDefaults(defineProps<CardProps>(), {
  padding: true
})
</script>

<template>
  <div class="rounded-lg border border-border bg-card text-card-foreground shadow-sm">
    <!-- Card Header -->
    <div v-if="title || description || $slots.header" class="flex flex-col space-y-1.5 p-6">
      <slot name="header">
        <h3 v-if="title" class="text-2xl font-semibold leading-none tracking-tight">
          {{ title }}
        </h3>
        <p v-if="description" class="text-sm text-muted-foreground">
          {{ description }}
        </p>
      </slot>
    </div>

    <!-- Card Content -->
    <div :class="['', padding ? 'p-6 pt-0' : '']">
      <slot />
    </div>

    <!-- Card Footer -->
    <div v-if="$slots.footer" class="flex items-center p-6 pt-0">
      <slot name="footer" />
    </div>
  </div>
</template>
