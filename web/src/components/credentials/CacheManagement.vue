<script setup lang="ts">
/**
 * CacheManagement - Gemini Context Cache 管理组件
 * 显示缓存列表，支持创建、开关、删除缓存
 */
import { ref, onMounted, computed } from 'vue'
import UiButton from '@/components/ui/Button.vue'
import {
  Database,
  RefreshCw,
  Trash2,
  Power,
  PowerOff,
  Clock,
  Zap,
  ChevronDown,
  ChevronUp
} from 'lucide-vue-next'
import { toast } from '@/composables/useToast'
import { useConfirm } from '@/composables/useConfirm'
import {
  listCaches,
  getCacheStats,
  toggleCache,
  deleteCache,
  cleanupExpiredCaches,
  formatExpireTime,
  formatTokenCount,
  type CacheRecord,
  type CacheStats
} from '@/api/cache'

const { confirm } = useConfirm()

// 状态
const caches = ref<CacheRecord[]>([])
const stats = ref<CacheStats>({
  total: 0,
  enabled: 0,
  expired: 0,
  usable: 0,
  total_tokens: 0,
  total_usage: 0,
})
const loading = ref(false)
const expanded = ref(true)
const showExpired = ref(false)

// 计算属性
const displayedCaches = computed(() => {
  if (showExpired.value) {
    return caches.value
  }
  return caches.value.filter(c => !c.is_expired)
})

// 加载数据
async function loadData() {
  loading.value = true
  try {
    const [cachesData, statsData] = await Promise.all([
      listCaches({ include_expired: true }),
      getCacheStats()
    ])
    caches.value = cachesData
    stats.value = statsData
  } catch (err) {
    console.error('Failed to load cache data:', err)
    toast.error('加载缓存数据失败')
  } finally {
    loading.value = false
  }
}

// 切换缓存状态
async function handleToggle(cache: CacheRecord) {
  try {
    const result = await toggleCache({
      cache_name: cache.cache_name,
      enabled: !cache.enabled
    })
    if (result.success) {
      toast.success(result.message)
      await loadData()
    } else {
      toast.error(result.message)
    }
  } catch {
    toast.error('操作失败')
  }
}

// 删除缓存
async function handleDelete(cache: CacheRecord) {
  const confirmed = await confirm({
    title: '确认删除',
    message: `确定要删除缓存 "${cache.display_name}" 吗？`,
    confirmText: '删除',
    confirmVariant: 'destructive'
  })

  if (!confirmed) return

  try {
    const result = await deleteCache({
      cache_name: cache.cache_name,
      delete_remote: true
    })
    if (result.success) {
      toast.success(result.message)
      await loadData()
    } else {
      toast.error(result.message)
    }
  } catch {
    toast.error('删除失败')
  }
}

// 清理过期缓存
async function handleCleanup() {
  try {
    const result = await cleanupExpiredCaches()
    if (result.success) {
      toast.success(result.message)
      await loadData()
    } else {
      toast.error(result.message)
    }
  } catch {
    toast.error('清理失败')
  }
}

// 状态样式
function getStatusClass(cache: CacheRecord): string {
  if (cache.is_expired) {
    return 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400'
  }
  if (cache.enabled) {
    return 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400'
  }
  return 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/30 dark:text-yellow-400'
}

function getStatusText(cache: CacheRecord): string {
  if (cache.is_expired) return '已过期'
  if (cache.enabled) return '启用'
  return '禁用'
}

onMounted(() => {
  loadData()
})
</script>

<template>
  <div class="rounded-lg border border-border bg-background">
    <!-- Header -->
    <div
      class="flex items-center justify-between p-4 border-b border-border cursor-pointer hover:bg-muted/50 transition-colors"
      @click="expanded = !expanded"
    >
      <div class="flex items-center gap-3">
        <Database class="h-5 w-5 text-primary" />
        <h3 class="font-semibold">Context Cache</h3>
        <span class="px-2 py-0.5 text-xs rounded-full bg-muted">
          {{ stats.usable }} 可用 / {{ stats.total }} 总计
        </span>
      </div>
      <div class="flex items-center gap-2">
        <UiButton
          v-if="stats.expired > 0"
          variant="ghost"
          size="sm"
          @click.stop="handleCleanup"
          title="清理过期缓存"
        >
          <Trash2 class="h-4 w-4 mr-1" />
          清理 {{ stats.expired }} 个过期
        </UiButton>
        <UiButton
          variant="ghost"
          size="icon"
          :loading="loading"
          @click.stop="loadData"
          title="刷新"
        >
          <RefreshCw class="h-4 w-4" />
        </UiButton>
        <component
          :is="expanded ? ChevronUp : ChevronDown"
          class="h-5 w-5 text-muted-foreground"
        />
      </div>
    </div>

    <!-- Content -->
    <div v-show="expanded" class="p-4">
      <!-- Stats Row -->
      <div class="grid grid-cols-4 gap-4 mb-4">
        <div class="text-center p-3 rounded-lg bg-muted/50">
          <div class="text-2xl font-bold text-primary">{{ stats.usable }}</div>
          <div class="text-xs text-muted-foreground">可用缓存</div>
        </div>
        <div class="text-center p-3 rounded-lg bg-muted/50">
          <div class="text-2xl font-bold">{{ formatTokenCount(stats.total_tokens) }}</div>
          <div class="text-xs text-muted-foreground">缓存 Tokens</div>
        </div>
        <div class="text-center p-3 rounded-lg bg-muted/50">
          <div class="text-2xl font-bold">{{ stats.total_usage }}</div>
          <div class="text-xs text-muted-foreground">总使用次数</div>
        </div>
        <div class="text-center p-3 rounded-lg bg-muted/50">
          <div class="text-2xl font-bold text-yellow-600">{{ stats.expired }}</div>
          <div class="text-xs text-muted-foreground">已过期</div>
        </div>
      </div>

      <!-- Toggle Expired -->
      <div class="flex items-center gap-2 mb-4">
        <label class="flex items-center gap-2 text-sm cursor-pointer">
          <input
            type="checkbox"
            v-model="showExpired"
            class="rounded border-gray-300"
          />
          显示已过期缓存
        </label>
      </div>

      <!-- Cache List -->
      <div v-if="displayedCaches.length === 0" class="text-center py-8 text-muted-foreground">
        <Database class="h-12 w-12 mx-auto mb-2 opacity-50" />
        <p>暂无缓存</p>
        <p class="text-xs mt-1">通过 API 创建缓存后，将在此处显示</p>
      </div>

      <div v-else class="space-y-3">
        <div
          v-for="cache in displayedCaches"
          :key="cache.cache_name"
          class="flex items-center justify-between p-3 rounded-lg border bg-card hover:bg-muted/50 transition-colors"
          :class="{ 'opacity-60': cache.is_expired }"
        >
          <div class="flex-1 min-w-0">
            <div class="flex items-center gap-2">
              <span class="font-medium truncate">{{ cache.display_name }}</span>
              <span
                :class="[
                  'px-2 py-0.5 text-xs rounded-full',
                  getStatusClass(cache)
                ]"
              >
                {{ getStatusText(cache) }}
              </span>
            </div>
            <div class="flex items-center gap-4 mt-1 text-xs text-muted-foreground">
              <span class="flex items-center gap-1">
                <Zap class="h-3 w-3" />
                {{ cache.model }}
              </span>
              <span class="flex items-center gap-1">
                <Clock class="h-3 w-3" />
                {{ formatExpireTime(cache.expires_at) }}
              </span>
              <span>{{ formatTokenCount(cache.token_count) }} tokens</span>
              <span>使用 {{ cache.usage_count }} 次</span>
            </div>
            <div class="text-xs text-muted-foreground mt-1 truncate">
              {{ cache.content_summary }}
            </div>
          </div>
          <div class="flex items-center gap-2 ml-4">
            <UiButton
              variant="ghost"
              size="icon"
              @click="handleToggle(cache)"
              :title="cache.enabled ? '禁用' : '启用'"
              :disabled="cache.is_expired"
            >
              <Power v-if="cache.enabled" class="h-4 w-4 text-green-600" />
              <PowerOff v-else class="h-4 w-4 text-gray-400" />
            </UiButton>
            <UiButton
              variant="ghost"
              size="icon"
              @click="handleDelete(cache)"
              title="删除"
              class="hover:bg-destructive/10 hover:text-destructive"
            >
              <Trash2 class="h-4 w-4" />
            </UiButton>
          </div>
        </div>
      </div>

      <!-- API Usage Hint -->
      <div class="mt-4 p-3 rounded-lg bg-blue-50 dark:bg-blue-950/30 text-xs">
        <p class="font-medium text-blue-700 dark:text-blue-300 mb-1">如何使用缓存</p>
        <p class="text-blue-600 dark:text-blue-400">
          在 Chat API 请求中添加 <code class="bg-blue-100 dark:bg-blue-900 px-1 rounded">cache_name</code>
          或 <code class="bg-blue-100 dark:bg-blue-900 px-1 rounded">use_cache: true</code> 参数
        </p>
      </div>
    </div>
  </div>
</template>
