<script setup lang="ts">
/**
 * ModelSelector - 模型选择器组件
 * Requirements: 10.1, 10.2, 10.5, 10.6, 10.8
 * - 10.1: 按 Provider 分组显示模型
 * - 10.2: 显示 Provider 名称作为分组标题
 * - 10.5: 使用 provider/model 格式显示
 * - 10.6: 显示模型能力标签（视觉、推理等）
 * - 10.8: 支持搜索过滤功能
 */
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { ChevronDown, Search, Eye, Brain, Image, Video, MessageSquare, Zap } from 'lucide-vue-next'
import type { ProviderCapability } from '@/types'

/** 模型信息 */
export interface ModelItem {
  id: string
  name: string
  provider: string
  provider_display: string
  capabilities: ProviderCapability[]
  max_tokens: number
  is_default?: boolean
}

/** 按 Provider 分组的模型 */
export interface ModelGroup {
  provider: string
  provider_display: string
  models: ModelItem[]
}

const props = defineProps<{
  /** 当前选中的模型 ID */
  modelValue: string
  /** 可用模型列表 */
  models: ModelItem[]
  /** 是否禁用 */
  disabled?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string]
  'change': [model: ModelItem | undefined]
}>()

// 状态
const isOpen = ref(false)
const search = ref('')
const dropdownRef = ref<HTMLElement | null>(null)
const buttonRef = ref<HTMLElement | null>(null)

// 当前选中的模型
const selectedModel = computed(() => {
  return props.models.find(m => m.id === props.modelValue)
})

// 按 Provider 分组的模型
const groupedModels = computed((): ModelGroup[] => {
  const groups: Record<string, ModelGroup> = {}
  
  for (const model of props.models) {
    if (!groups[model.provider]) {
      groups[model.provider] = {
        provider: model.provider,
        provider_display: model.provider_display,
        models: []
      }
    }
    groups[model.provider].models.push(model)
  }
  
  // 按 provider 名称排序
  return Object.values(groups).sort((a, b) => 
    a.provider_display.localeCompare(b.provider_display)
  )
})

// 过滤后的分组
const filteredGroups = computed((): ModelGroup[] => {
  const query = search.value.toLowerCase().trim()
  if (!query) return groupedModels.value
  
  return groupedModels.value
    .map(group => ({
      ...group,
      models: group.models.filter(model => 
        model.name.toLowerCase().includes(query) ||
        model.id.toLowerCase().includes(query) ||
        model.provider.toLowerCase().includes(query) ||
        model.provider_display.toLowerCase().includes(query)
      )
    }))
    .filter(group => group.models.length > 0)
})

// 获取能力图标组件
function getCapabilityIcon(capability: ProviderCapability) {
  switch (capability) {
    case 'vision':
      return Eye
    case 'reasoning':
      return Brain
    case 'image_generation':
      return Image
    case 'video_generation':
      return Video
    case 'streaming':
      return Zap
    case 'chat':
    default:
      return MessageSquare
  }
}

// 获取能力标签
function getCapabilityLabel(capability: ProviderCapability): string {
  switch (capability) {
    case 'vision':
      return '视觉'
    case 'reasoning':
      return '推理'
    case 'image_generation':
      return '图片生成'
    case 'video_generation':
      return '视频生成'
    case 'streaming':
      return '流式'
    case 'chat':
      return '对话'
    default:
      return capability
  }
}

// 获取能力标签样式
function getCapabilityClass(capability: ProviderCapability): string {
  switch (capability) {
    case 'vision':
      return 'bg-blue-100 text-blue-700 dark:bg-blue-900 dark:text-blue-300'
    case 'reasoning':
      return 'bg-purple-100 text-purple-700 dark:bg-purple-900 dark:text-purple-300'
    case 'image_generation':
      return 'bg-green-100 text-green-700 dark:bg-green-900 dark:text-green-300'
    case 'video_generation':
      return 'bg-orange-100 text-orange-700 dark:bg-orange-900 dark:text-orange-300'
    default:
      return 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300'
  }
}

// 选择模型
function selectModel(model: ModelItem) {
  emit('update:modelValue', model.id)
  emit('change', model)
  isOpen.value = false
  search.value = ''
}

// 切换下拉框
function toggleDropdown() {
  if (props.disabled) return
  isOpen.value = !isOpen.value
  if (isOpen.value) {
    search.value = ''
  }
}

// 点击外部关闭
function handleClickOutside(event: MouseEvent) {
  const target = event.target as Node
  if (
    dropdownRef.value && 
    !dropdownRef.value.contains(target) &&
    buttonRef.value &&
    !buttonRef.value.contains(target)
  ) {
    isOpen.value = false
  }
}

// 键盘导航
function handleKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    isOpen.value = false
  }
}

// 监听点击外部
onMounted(() => {
  document.addEventListener('click', handleClickOutside)
  document.addEventListener('keydown', handleKeydown)
})

onUnmounted(() => {
  document.removeEventListener('click', handleClickOutside)
  document.removeEventListener('keydown', handleKeydown)
})

// 当模型列表变化时，检查当前选中的模型是否仍然可用
watch(() => props.models, (newModels) => {
  if (props.modelValue && !newModels.find(m => m.id === props.modelValue)) {
    // 当前模型不可用，选择第一个默认模型或第一个可用模型
    const defaultModel = newModels.find(m => m.is_default) || newModels[0]
    if (defaultModel) {
      emit('update:modelValue', defaultModel.id)
      emit('change', defaultModel)
    }
  }
}, { immediate: true })
</script>

<template>
  <div class="relative">
    <!-- 触发按钮 -->
    <button
      ref="buttonRef"
      type="button"
      :disabled="disabled"
      class="flex items-center gap-2 px-3 py-2 rounded-lg border border-input bg-background hover:bg-muted transition-colors min-w-[200px] text-left"
      :class="{ 'opacity-50 cursor-not-allowed': disabled }"
      @click="toggleDropdown"
    >
      <span class="flex-1 truncate text-sm">
        {{ selectedModel?.name || '选择模型' }}
      </span>
      <ChevronDown 
        class="h-4 w-4 text-muted-foreground transition-transform" 
        :class="{ 'rotate-180': isOpen }"
      />
    </button>

    <!-- 下拉面板 -->
    <Transition
      enter-active-class="transition ease-out duration-100"
      enter-from-class="transform opacity-0 scale-95"
      enter-to-class="transform opacity-100 scale-100"
      leave-active-class="transition ease-in duration-75"
      leave-from-class="transform opacity-100 scale-100"
      leave-to-class="transform opacity-0 scale-95"
    >
      <div
        v-if="isOpen"
        ref="dropdownRef"
        class="absolute top-full left-0 mt-1 w-80 bg-background border border-border rounded-lg shadow-lg z-50"
      >
        <!-- 搜索框 -->
        <div class="p-2 border-b border-border">
          <div class="relative">
            <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <input
              v-model="search"
              type="text"
              placeholder="搜索模型..."
              class="w-full pl-8 pr-3 py-1.5 text-sm rounded-md border border-input bg-background focus:outline-none focus:ring-1 focus:ring-ring"
              @click.stop
            />
          </div>
        </div>

        <!-- 模型列表 -->
        <div class="max-h-80 overflow-y-auto">
          <!-- 无结果 -->
          <div
            v-if="filteredGroups.length === 0"
            class="px-3 py-4 text-center text-sm text-muted-foreground"
          >
            未找到匹配的模型
          </div>

          <!-- 分组列表 -->
          <div v-for="group in filteredGroups" :key="group.provider" class="py-1">
            <!-- Provider 分组标题 -->
            <div class="px-3 py-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wider flex items-center gap-2">
              {{ group.provider_display }}
              <span class="text-xs font-normal normal-case">({{ group.models.length }})</span>
            </div>

            <!-- 模型列表 -->
            <button
              v-for="model in group.models"
              :key="model.id"
              type="button"
              class="w-full px-3 py-2 text-left hover:bg-muted transition-colors flex items-start justify-between gap-2"
              :class="{ 'bg-muted': model.id === modelValue }"
              @click="selectModel(model)"
            >
              <div class="flex-1 min-w-0">
                <div class="flex items-center gap-2">
                  <span class="text-sm font-medium truncate">{{ model.name }}</span>
                  <span 
                    v-if="model.is_default" 
                    class="text-xs px-1.5 py-0.5 rounded bg-primary/10 text-primary"
                  >
                    默认
                  </span>
                </div>
                <div class="text-xs text-muted-foreground truncate mt-0.5">
                  {{ model.id }}
                </div>
              </div>
              
              <!-- 能力标签 -->
              <div class="flex flex-wrap gap-1 justify-end max-w-[120px]">
                <span
                  v-for="cap in model.capabilities.filter(c => c !== 'chat' && c !== 'streaming')"
                  :key="cap"
                  :class="getCapabilityClass(cap)"
                  class="inline-flex items-center gap-0.5 text-xs px-1.5 py-0.5 rounded"
                  :title="getCapabilityLabel(cap)"
                >
                  <component :is="getCapabilityIcon(cap)" class="h-3 w-3" />
                </span>
              </div>
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </div>
</template>
