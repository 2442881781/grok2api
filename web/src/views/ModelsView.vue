<script setup lang="ts">
/**
 * ModelsView - 模型广场页面
 * 左侧筛选栏 + 右侧卡片列表布局
 */
import { onMounted, ref, computed } from 'vue'
import { storeToRefs } from 'pinia'
import { useModelsStore } from '@/stores/models'
import { toast } from '@/composables/useToast'
import AppHeader from '@/components/layout/AppHeader.vue'
import UiButton from '@/components/ui/Button.vue'
import ModelConfigModal from '@/components/models/ModelConfigModal.vue'
import { RefreshCw, Search, LayoutGrid, List, Check, Sparkles, MessageSquare, Image, Video, Brain, Zap, Settings2 } from 'lucide-vue-next'
import type { ModelFilters as ModelFiltersType, ModelCapability, ModelInfo } from '@/types/model'

const modelsStore = useModelsStore()
const {
  models,
  providers,
  loading,
  filters,
  filteredModels,
  availableProviders,
  stats
} = storeToRefs(modelsStore)

const refreshing = ref(false)
const searchQuery = ref('')
const viewMode = ref<'grid' | 'list'>('grid')

// 标签筛选（context_window 范围）
const contextTags = [
  { label: '全部标签', value: 'all' },
  { label: '128k', value: '128000' },
  { label: '64k', value: '64000' },
  { label: '32k', value: '32000' },
  { label: '16k', value: '16000' },
  { label: '8k', value: '8000' },
  { label: '4k', value: '4000' },
]
const selectedContextTag = ref('all')

// 能力筛选
const capabilityOptions: { label: string; value: ModelCapability; icon: any }[] = [
  { label: '对话', value: 'chat', icon: MessageSquare },
  { label: '视觉', value: 'vision', icon: Image },
  { label: '图像生成', value: 'image_generation', icon: Sparkles },
  { label: '视频生成', value: 'video_generation', icon: Video },
  { label: '推理', value: 'reasoning', icon: Brain },
  { label: '流式', value: 'streaming', icon: Zap },
]
const selectedCapabilities = ref<ModelCapability[]>([])

// 计算过滤后的模型
const displayModels = computed(() => {
  let result = filteredModels.value

  // 搜索过滤
  if (searchQuery.value) {
    const query = searchQuery.value.toLowerCase()
    result = result.filter(m => 
      m.id.toLowerCase().includes(query) || 
      m.name.toLowerCase().includes(query)
    )
  }

  // 上下文窗口过滤
  if (selectedContextTag.value !== 'all') {
    const maxContext = parseInt(selectedContextTag.value)
    result = result.filter(m => m.context_window <= maxContext)
  }

  // 能力过滤
  if (selectedCapabilities.value.length > 0) {
    result = result.filter(m => 
      selectedCapabilities.value.every(cap => m.capabilities.includes(cap))
    )
  }

  return result
})

onMounted(async () => {
  await loadData()
})

async function loadData() {
  refreshing.value = true
  try {
    await Promise.all([
      modelsStore.fetchModels(),
      modelsStore.fetchProviders()
    ])
  } catch {
    toast.error('加载模型列表失败')
  } finally {
    refreshing.value = false
  }
}

async function handleRefresh() {
  await loadData()
  toast.success('刷新成功')
}

function selectProvider(provider: string) {
  modelsStore.setFilters({ provider })
}

function toggleCapability(cap: ModelCapability) {
  const idx = selectedCapabilities.value.indexOf(cap)
  if (idx >= 0) {
    selectedCapabilities.value.splice(idx, 1)
  } else {
    selectedCapabilities.value.push(cap)
  }
}

function resetFilters() {
  modelsStore.resetFilters()
  searchQuery.value = ''
  selectedContextTag.value = 'all'
  selectedCapabilities.value = []
}

function getProviderIcon(provider: string): string {
  const icons: Record<string, string> = {
    'openai': '🤖',
    'claude': '🧠',
    'gemini': '✨',
    'vertex-gemini': '☁️',
    'grok': '⚡',
    'kiro': '🎯',
  }
  return icons[provider] || '🔮'
}

function getCapabilityLabel(cap: ModelCapability): string {
  const labels: Record<ModelCapability, string> = {
    'chat': '对话',
    'vision': '视觉',
    'image_generation': '图像',
    'video_generation': '视频',
    'reasoning': '推理',
    'streaming': '流式',
  }
  return labels[cap] || cap
}

function formatContextWindow(size: number): string {
  if (size >= 1000000) return `${(size / 1000000).toFixed(1)}M`
  if (size >= 1000) return `${(size / 1000).toFixed(0)}k`
  return size.toString()
}

// ==================== 模型配置弹窗 ====================
const showConfigModal = ref(false)
const configModelId = ref('')
const configModelName = ref('')

// 检查模型是否支持配置（目前只有 Vertex AI 的 Gemini 3 系列）
function hasConfigurableFeatures(model: ModelInfo): boolean {
  return model.provider === 'vertex-gemini' && model.id.includes('gemini-3')
}

// 打开配置弹窗
function openConfigModal(model: ModelInfo) {
  configModelId.value = model.id
  configModelName.value = model.name
  showConfigModal.value = true
}

// 关闭配置弹窗
function closeConfigModal() {
  showConfigModal.value = false
}

// 配置保存后刷新
function onConfigSaved() {
  toast.success('模型配置已更新')
}
</script>

<template>
  <div class="min-h-screen bg-background">
    <AppHeader />
    
    <main class="flex">
      <!-- 左侧筛选栏 -->
      <aside class="w-64 flex-shrink-0 border-r border-border bg-muted/30 p-4 min-h-[calc(100vh-64px)] overflow-y-auto">
        <div class="flex items-center justify-between mb-4">
          <h3 class="font-semibold text-foreground">筛选</h3>
          <button 
            @click="resetFilters"
            class="text-xs text-primary hover:underline"
          >
            重置
          </button>
        </div>

        <!-- 供应商筛选 -->
        <div class="mb-6">
          <h4 class="text-sm font-medium text-foreground mb-3">供应商</h4>
          <div class="flex flex-wrap gap-2">
            <button
              @click="selectProvider('all')"
              :class="[
                'px-3 py-1.5 text-xs rounded-md transition-colors',
                filters.provider === 'all' 
                  ? 'bg-primary text-primary-foreground' 
                  : 'bg-muted hover:bg-muted/80 text-foreground'
              ]"
            >
              全部供应商
            </button>
            <button
              v-for="provider in availableProviders"
              :key="provider"
              @click="selectProvider(provider)"
              :class="[
                'px-3 py-1.5 text-xs rounded-md transition-colors flex items-center gap-1',
                filters.provider === provider 
                  ? 'bg-primary text-primary-foreground' 
                  : 'bg-muted hover:bg-muted/80 text-foreground'
              ]"
            >
              <span>{{ getProviderIcon(provider) }}</span>
              <span class="capitalize">{{ provider }}</span>
            </button>
          </div>
        </div>

        <!-- 标签筛选（上下文窗口） -->
        <div class="mb-6">
          <h4 class="text-sm font-medium text-foreground mb-3">标签</h4>
          <div class="flex flex-wrap gap-2">
            <button
              v-for="tag in contextTags"
              :key="tag.value"
              @click="selectedContextTag = tag.value"
              :class="[
                'px-3 py-1.5 text-xs rounded-md transition-colors',
                selectedContextTag === tag.value 
                  ? 'bg-primary text-primary-foreground' 
                  : 'bg-muted hover:bg-muted/80 text-foreground'
              ]"
            >
              {{ tag.label }}
            </button>
          </div>
        </div>

        <!-- 可用令牌分组（能力筛选） -->
        <div class="mb-6">
          <h4 class="text-sm font-medium text-foreground mb-3">能力筛选</h4>
          <div class="flex flex-wrap gap-2">
            <button
              v-for="cap in capabilityOptions"
              :key="cap.value"
              @click="toggleCapability(cap.value)"
              :class="[
                'px-3 py-1.5 text-xs rounded-md transition-colors flex items-center gap-1',
                selectedCapabilities.includes(cap.value) 
                  ? 'bg-primary text-primary-foreground' 
                  : 'bg-muted hover:bg-muted/80 text-foreground'
              ]"
            >
              <component :is="cap.icon" class="w-3 h-3" />
              <span>{{ cap.label }}</span>
            </button>
          </div>
        </div>

        <!-- 统计信息 -->
        <div class="pt-4 border-t border-border">
          <h4 class="text-sm font-medium text-foreground mb-3">统计</h4>
          <div class="space-y-2 text-xs text-muted-foreground">
            <div class="flex justify-between">
              <span>总模型数</span>
              <span class="font-medium text-foreground">{{ stats.total }}</span>
            </div>
            <div v-for="(count, provider) in stats.byProvider" :key="provider" class="flex justify-between">
              <span class="capitalize">{{ provider }}</span>
              <span class="font-medium text-foreground">{{ count }}</span>
            </div>
          </div>
        </div>
      </aside>

      <!-- 右侧主内容区 -->
      <div class="flex-1 p-6 overflow-y-auto">
        <!-- 顶部标题栏 -->
        <div class="mb-6">
          <div class="flex items-center gap-2 mb-2">
            <div class="px-3 py-1 bg-primary/10 text-primary text-sm font-medium rounded-md">
              全部供应商
            </div>
            <span class="text-sm text-muted-foreground">
              共 {{ displayModels.length }} 个模型
            </span>
          </div>
          <p class="text-sm text-muted-foreground">
            查看所有可用的AI模型供应商，包括众多知名供应商的模型。
          </p>
        </div>

        <!-- 搜索和工具栏 -->
        <div class="flex items-center justify-between mb-6">
          <div class="relative flex-1 max-w-md">
            <Search class="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
            <input
              v-model="searchQuery"
              type="text"
              placeholder="模糊搜索模型名称"
              class="w-full pl-10 pr-4 py-2 text-sm border border-border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary/20"
            />
          </div>
          
          <div class="flex items-center gap-2">
            <UiButton
              variant="ghost"
              size="icon"
              :loading="refreshing"
              @click="handleRefresh"
              title="刷新列表"
            >
              <RefreshCw class="h-4 w-4" />
            </UiButton>
            <div class="flex border border-border rounded-lg overflow-hidden">
              <button
                @click="viewMode = 'grid'"
                :class="[
                  'p-2 transition-colors',
                  viewMode === 'grid' ? 'bg-primary text-primary-foreground' : 'hover:bg-muted'
                ]"
              >
                <LayoutGrid class="w-4 h-4" />
              </button>
              <button
                @click="viewMode = 'list'"
                :class="[
                  'p-2 transition-colors',
                  viewMode === 'list' ? 'bg-primary text-primary-foreground' : 'hover:bg-muted'
                ]"
              >
                <List class="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>

        <!-- 模型卡片列表 -->
        <div v-if="loading" class="flex items-center justify-center py-20">
          <div class="animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
        </div>

        <div v-else-if="displayModels.length === 0" class="text-center py-20 text-muted-foreground">
          <p>没有找到匹配的模型</p>
        </div>

        <div 
          v-else
          :class="[
            'gap-4',
            viewMode === 'grid' ? 'grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3' : 'flex flex-col'
          ]"
        >
          <div
            v-for="model in displayModels"
            :key="model.id"
            class="border border-border rounded-lg p-4 bg-background hover:shadow-md transition-shadow"
          >
            <!-- 卡片头部 -->
            <div class="flex items-start justify-between mb-3">
              <div class="flex items-center gap-3">
                <div class="w-10 h-10 rounded-lg bg-muted flex items-center justify-center text-lg">
                  {{ getProviderIcon(model.provider) }}
                </div>
                <div>
                  <h3 class="font-medium text-foreground text-sm">{{ model.name }}</h3>
                  <p class="text-xs text-muted-foreground capitalize">{{ model.provider }}</p>
                </div>
              </div>
              <div class="flex items-center gap-2">
                <!-- 配置按钮 (仅支持配置的模型显示) -->
                <button
                  v-if="hasConfigurableFeatures(model)"
                  @click.stop="openConfigModal(model)"
                  class="p-1.5 rounded-md hover:bg-primary/10 text-muted-foreground hover:text-primary transition-colors"
                  title="配置模型功能"
                >
                  <Settings2 class="w-4 h-4" />
                </button>
                <div v-if="model.is_default" class="flex items-center gap-1 text-xs text-green-600">
                  <Check class="w-3 h-3" />
                  <span>默认</span>
                </div>
              </div>
            </div>

            <!-- 模型描述 -->
            <p class="text-xs text-muted-foreground mb-3 line-clamp-2">
              {{ model.id }} 是由 {{ model.provider }} 提供的人工智能模型。
            </p>

            <!-- 能力标签 -->
            <div class="flex flex-wrap gap-1 mb-3">
              <span
                v-for="cap in model.capabilities.slice(0, 4)"
                :key="cap"
                class="px-2 py-0.5 text-xs bg-primary/10 text-primary rounded"
              >
                {{ getCapabilityLabel(cap) }}
              </span>
              <span
                v-if="model.capabilities.length > 4"
                class="px-2 py-0.5 text-xs bg-muted text-muted-foreground rounded"
              >
                +{{ model.capabilities.length - 4 }}
              </span>
            </div>

            <!-- 底部信息 -->
            <div class="flex items-center justify-between text-xs text-muted-foreground pt-3 border-t border-border">
              <span>上下文: {{ formatContextWindow(model.context_window) }}</span>
              <span>最大输出: {{ formatContextWindow(model.max_tokens) }}</span>
            </div>
          </div>
        </div>
      </div>
    </main>
    
    <!-- 模型配置弹窗 -->
    <ModelConfigModal
      v-if="showConfigModal"
      :model-id="configModelId"
      :model-name="configModelName"
      @close="closeConfigModal"
      @saved="onConfigSaved"
    />
  </div>
</template>

<style scoped>
.line-clamp-2 {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
