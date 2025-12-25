<script setup lang="ts">
/**
 * SettingsView - 配置管理页面
 * Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 9.1, 9.6, 9.7
 */
import { ref, onMounted, computed } from 'vue'
import { storeToRefs } from 'pinia'
import { useSettingsStore } from '@/stores/settings'
import { toast } from '@/composables/useToast'
import { useConfirm } from '@/composables/useConfirm'
import AppHeader from '@/components/layout/AppHeader.vue'
import UiCard from '@/components/ui/Card.vue'
import UiButton from '@/components/ui/Button.vue'
import UiInput from '@/components/ui/Input.vue'
import UiSelect from '@/components/ui/Select.vue'
import ProviderSettingsCard from '@/components/settings/ProviderSettingsCard.vue'
import type { GlobalConfig, GrokConfig, ProviderConfigDetail } from '@/types'
import { Save, RefreshCw, Trash2, HardDrive, Image, Video, Cpu } from 'lucide-vue-next'

const settingsStore = useSettingsStore()
const { confirm } = useConfirm()

const { 
  global: globalConfig, 
  grok: grokConfig, 
  cache, 
  loading,
  providers,
  providerConfigs,
  providersLoading
} = storeToRefs(settingsStore)

// Local form state
const globalForm = ref<Partial<GlobalConfig>>({})
const grokForm = ref<Partial<GrokConfig>>({})

// Loading states
const savingGlobal = ref(false)
const savingGrok = ref(false)
const clearingAll = ref(false)
const clearingImages = ref(false)
const clearingVideos = ref(false)

// 可重试状态码字符串（用于输入框）
const retryStatusCodesStr = ref('401,429')

// Provider saving states
const savingProviders = ref<Record<string, boolean>>({})

// Computed: Provider configs as array for rendering
const providerConfigsList = computed((): ProviderConfigDetail[] => {
  return Object.values(providerConfigs.value)
})

// Select options
const logLevelOptions = [
  { value: 'DEBUG', label: 'DEBUG' },
  { value: 'INFO', label: 'INFO' },
  { value: 'WARNING', label: 'WARNING' },
  { value: 'ERROR', label: 'ERROR' }
]

const imageModeOptions = [
  { value: 'url', label: 'URL 模式' },
  { value: 'base64', label: 'Base64 模式' }
]

// Computed: Check if forms have changes (used for future UI feedback)
const _hasGlobalChanges = computed(() => {
  if (!globalConfig.value) return false
  return JSON.stringify(globalForm.value) !== JSON.stringify({
    admin_username: globalConfig.value.admin_username,
    admin_password: '',
    log_level: globalConfig.value.log_level,
    image_mode: globalConfig.value.image_mode,
    base_url: globalConfig.value.base_url,
    image_cache_max_size: globalConfig.value.image_cache_max_size,
    video_cache_max_size: globalConfig.value.video_cache_max_size
  })
})

const _hasGrokChanges = computed(() => {
  if (!grokConfig.value) return false
  return JSON.stringify(grokForm.value) !== JSON.stringify(grokConfig.value)
})

// Export for potential future use
void _hasGlobalChanges
void _hasGrokChanges

// Initialize form data from store
function initForms() {
  if (globalConfig.value) {
    globalForm.value = {
      admin_username: globalConfig.value.admin_username,
      admin_password: '',
      log_level: globalConfig.value.log_level,
      image_mode: globalConfig.value.image_mode,
      base_url: globalConfig.value.base_url,
      image_cache_max_size: globalConfig.value.image_cache_max_size,
      video_cache_max_size: globalConfig.value.video_cache_max_size
    }
  }
  if (grokConfig.value) {
    grokForm.value = { ...grokConfig.value }
    // 处理可重试状态码
    if (grokConfig.value.retry_status_codes) {
      retryStatusCodesStr.value = grokConfig.value.retry_status_codes.join(',')
    }
  }
}

// Load settings on mount
onMounted(async () => {
  try {
    await Promise.all([
      settingsStore.fetchSettings(),
      settingsStore.fetchCacheSize(),
      loadProviders()
    ])
    initForms()
  } catch {
    toast.error('加载配置失败')
  }
})

// Load providers and their configs
async function loadProviders() {
  try {
    await settingsStore.fetchProviders()
    await settingsStore.fetchProviderConfigs()
  } catch (error) {
    console.error('Failed to load providers:', error)
  }
}

// Save global settings
async function handleSaveGlobal() {
  savingGlobal.value = true
  try {
    const configToSave: Partial<GlobalConfig> = { ...globalForm.value }
    // Only include password if it's been changed
    if (!configToSave.admin_password) {
      delete configToSave.admin_password
    }
    await settingsStore.saveSettings({ global_config: configToSave })
    toast.success('全局配置已保存')
    // Refresh to get updated data
    await settingsStore.fetchSettings()
    initForms()
  } catch {
    toast.error('保存全局配置失败')
  } finally {
    savingGlobal.value = false
  }
}

// Save Grok settings
async function handleSaveGrok() {
  savingGrok.value = true
  try {
    // 处理可重试状态码
    const retryCodes = retryStatusCodesStr.value
      .split(',')
      .map(c => parseInt(c.trim()))
      .filter(c => !isNaN(c))
    
    const configToSave = {
      ...grokForm.value,
      retry_status_codes: retryCodes
    } as GrokConfig
    
    await settingsStore.saveSettings({ grok_config: configToSave })
    toast.success('Grok 配置已保存')
    await settingsStore.fetchSettings()
    initForms()
  } catch {
    toast.error('保存 Grok 配置失败')
  } finally {
    savingGrok.value = false
  }
}

// Clear all cache
async function handleClearAllCache() {
  const confirmed = await confirm({
    title: '确认清理',
    message: '确定要清理所有缓存吗？此操作不可撤销。',
    confirmText: '清理',
    confirmVariant: 'destructive'
  })
  if (!confirmed) return

  clearingAll.value = true
  try {
    const result = await settingsStore.clearAllCache()
    if (result.success) {
      toast.success(`已清理 ${result.deleted_count || 0} 个缓存文件`)
    } else {
      toast.error(result.message || '清理缓存失败')
    }
  } catch {
    toast.error('清理缓存失败')
  } finally {
    clearingAll.value = false
  }
}

// Clear image cache
async function handleClearImageCache() {
  const confirmed = await confirm({
    title: '确认清理',
    message: '确定要清理图片缓存吗？',
    confirmText: '清理',
    confirmVariant: 'destructive'
  })
  if (!confirmed) return

  clearingImages.value = true
  try {
    const result = await settingsStore.clearImageCache()
    if (result.success) {
      toast.success(`已清理 ${result.deleted_count || 0} 个图片缓存`)
    } else {
      toast.error(result.message || '清理图片缓存失败')
    }
  } catch {
    toast.error('清理图片缓存失败')
  } finally {
    clearingImages.value = false
  }
}

// Clear video cache
async function handleClearVideoCache() {
  const confirmed = await confirm({
    title: '确认清理',
    message: '确定要清理视频缓存吗？',
    confirmText: '清理',
    confirmVariant: 'destructive'
  })
  if (!confirmed) return

  clearingVideos.value = true
  try {
    const result = await settingsStore.clearVideoCache()
    if (result.success) {
      toast.success(`已清理 ${result.deleted_count || 0} 个视频缓存`)
    } else {
      toast.error(result.message || '清理视频缓存失败')
    }
  } catch {
    toast.error('清理视频缓存失败')
  } finally {
    clearingVideos.value = false
  }
}

// Refresh cache size
async function handleRefreshCacheSize() {
  try {
    await settingsStore.fetchCacheSize()
    toast.success('缓存信息已刷新')
  } catch {
    toast.error('刷新缓存信息失败')
  }
}

// Save provider config
async function handleSaveProvider(name: string, config: Record<string, unknown>) {
  savingProviders.value[name] = true
  try {
    await settingsStore.saveProviderConfig(name, config)
    toast.success(`${name} 配置已保存`)
  } catch {
    toast.error(`保存 ${name} 配置失败`)
  } finally {
    savingProviders.value[name] = false
  }
}

// Toggle provider enabled state
async function handleToggleProvider(name: string, enabled: boolean) {
  try {
    await settingsStore.toggleProvider(name, enabled)
    toast.success(`${name} 已${enabled ? '启用' : '禁用'}`)
  } catch {
    toast.error(`切换 ${name} 状态失败`)
  }
}
</script>

<template>
  <div class="min-h-screen bg-background">
    <AppHeader />
    
    <main class="mx-auto max-w-7xl px-6 py-6">
      <div class="space-y-8">
    <!-- Loading State -->
    <div v-if="loading && !globalConfig" class="flex items-center justify-center py-12">
      <RefreshCw class="h-8 w-8 animate-spin text-muted-foreground" />
    </div>

    <template v-else>
      <!-- Global Settings Section -->
      <div>
        <div class="flex items-center justify-between mb-6">
          <h2 class="text-xl font-bold">全局配置</h2>
          <UiButton variant="secondary" :loading="savingGlobal" @click="handleSaveGlobal" class="hover:bg-primary hover:text-primary-foreground">
            保存配置
          </UiButton>
        </div>
        <div class="grid gap-4 lg:grid-cols-3">
          <!-- 系统设置 -->
          <div class="rounded-lg border border-border bg-background p-6">
            <h3 class="text-sm font-semibold mb-4">系统设置</h3>
            <div class="space-y-4">
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">登陆账户</label>
                <UiInput v-model="globalForm.admin_username" placeholder="admin" />
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">登陆密码</label>
                <UiInput v-model="globalForm.admin_password" type="password" placeholder="留空则不修改" />
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">日志级别</label>
                <UiSelect v-model="globalForm.log_level" :options="logLevelOptions" />
              </div>
            </div>
          </div>

          <!-- 媒体设置 -->
          <div class="rounded-lg border border-border bg-background p-6">
            <h3 class="text-sm font-semibold mb-4">媒体设置</h3>
            <div class="space-y-4">
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">图片模式</label>
                <UiSelect v-model="globalForm.image_mode" :options="imageModeOptions" />
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">服务网址</label>
                <UiInput v-model="globalForm.base_url" placeholder="http://localhost:8000" />
              </div>
              <div class="grid grid-cols-2 gap-3">
                <div>
                  <label class="text-sm font-medium text-muted-foreground mb-2 block">图片缓存 (MB)</label>
                  <UiInput v-model="globalForm.image_cache_max_size" type="number" placeholder="500" />
                </div>
                <div>
                  <label class="text-sm font-medium text-muted-foreground mb-2 block">视频缓存 (MB)</label>
                  <UiInput v-model="globalForm.video_cache_max_size" type="number" placeholder="1000" />
                </div>
              </div>
            </div>
          </div>

          <!-- 缓存管理 -->
          <div class="rounded-lg border border-border bg-background p-6">
            <h3 class="text-sm font-semibold mb-4">缓存管理</h3>
            <div class="space-y-4">
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">图片缓存</label>
                <div class="flex gap-2">
                  <UiInput :model-value="cache.image_size" readonly class="flex-1 bg-muted" />
                  <UiButton variant="secondary" size="icon" :loading="clearingImages" @click="handleClearImageCache" class="hover:bg-destructive hover:text-destructive-foreground">
                    <Trash2 class="h-4 w-4" />
                  </UiButton>
                </div>
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">视频缓存</label>
                <div class="flex gap-2">
                  <UiInput :model-value="cache.video_size" readonly class="flex-1 bg-muted" />
                  <UiButton variant="secondary" size="icon" :loading="clearingVideos" @click="handleClearVideoCache" class="hover:bg-destructive hover:text-destructive-foreground">
                    <Trash2 class="h-4 w-4" />
                  </UiButton>
                </div>
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">所有缓存</label>
                <div class="flex gap-2">
                  <UiInput :model-value="cache.total_size" readonly class="flex-1 bg-muted font-medium" />
                  <UiButton variant="secondary" size="icon" :loading="clearingAll" @click="handleClearAllCache" class="hover:bg-destructive hover:text-destructive-foreground">
                    <Trash2 class="h-4 w-4" />
                  </UiButton>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Grok Settings Section -->
      <div>
        <div class="flex items-center justify-between mb-6">
          <h2 class="text-xl font-bold">Grok 配置</h2>
          <UiButton variant="secondary" :loading="savingGrok" @click="handleSaveGrok" class="hover:bg-primary hover:text-primary-foreground">
            保存配置
          </UiButton>
        </div>
        <div class="grid gap-4 lg:grid-cols-3">
          <!-- 基础设置 -->
          <div class="rounded-lg border border-border bg-background p-6">
            <h3 class="text-sm font-semibold mb-4">基础设置</h3>
            <div class="space-y-4">
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">API Key</label>
                <UiInput v-model="grokForm.api_key" placeholder="" />
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">X Statsig ID</label>
                <div class="flex items-center gap-3">
                  <UiInput v-model="grokForm.x_statsig_id" class="flex-1" placeholder="" />
                  <label class="inline-flex items-center gap-2 cursor-pointer">
                    <span class="text-xs text-muted-foreground whitespace-nowrap">动态</span>
                    <div class="relative">
                      <input type="checkbox" v-model="grokForm.dynamic_statsig" class="sr-only peer" />
                      <div class="w-9 h-5 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-ring rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-primary"></div>
                    </div>
                  </label>
                </div>
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">过滤标签</label>
                <UiInput v-model="grokForm.filtered_tags" placeholder="xaiartifact,xai:tool_usage_card" />
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">显示思考</label>
                <UiSelect v-model="grokForm.show_thinking" :options="[{ value: true, label: '开启' }, { value: false, label: '关闭' }]" />
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">临时会话</label>
                <UiSelect v-model="grokForm.temporary" :options="[{ value: false, label: '关闭' }, { value: true, label: '开启' }]" />
              </div>
            </div>
          </div>

          <!-- 代理设置 -->
          <div class="rounded-lg border border-border bg-background p-6">
            <h3 class="text-sm font-semibold mb-4">代理设置</h3>
            <div class="space-y-4">
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">CF Clearance</label>
                <UiInput v-model="grokForm.cf_clearance" placeholder="" />
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">Proxy Url (服务代理)</label>
                <UiInput v-model="grokForm.proxy_url" placeholder="socks5://username:password@127.0.0.1:7890" />
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">Proxy Pool URL (代理池API)</label>
                <UiInput v-model="grokForm.proxy_pool_url" placeholder="http://your-proxy-api.com/get" />
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">Proxy Pool Interval (刷新间隔秒)</label>
                <UiInput v-model="grokForm.proxy_pool_interval" type="number" placeholder="300" />
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">Cache Proxy Url (缓存代理)</label>
                <UiInput v-model="grokForm.cache_proxy_url" placeholder="socks5://username:password@127.0.0.1:7890" />
              </div>
            </div>
          </div>

          <!-- 超时设置 -->
          <div class="rounded-lg border border-border bg-background p-6">
            <h3 class="text-sm font-semibold mb-4">超时设置</h3>
            <div class="space-y-4">
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">首次响应超时 (秒)</label>
                <UiInput v-model="grokForm.stream_first_response_timeout" type="number" placeholder="30" />
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">流式间隔超时 (秒)</label>
                <UiInput v-model="grokForm.stream_chunk_timeout" type="number" placeholder="120" />
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">生成总过程超时 (秒)</label>
                <UiInput v-model="grokForm.stream_total_timeout" type="number" placeholder="600" />
              </div>
              <div>
                <label class="text-sm font-medium text-muted-foreground mb-2 block">可重试状态码</label>
                <UiInput v-model="retryStatusCodesStr" placeholder="401,429" />
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Provider Settings Section -->
      <div v-if="providerConfigsList.length > 0">
        <div class="flex items-center justify-between mb-6">
          <div class="flex items-center gap-2">
            <Cpu class="h-5 w-5 text-muted-foreground" />
            <h2 class="text-xl font-bold">AI Provider 配置</h2>
          </div>
          <div class="flex items-center gap-2">
            <span class="text-sm text-muted-foreground">
              {{ providers.filter(p => p.enabled).length }} / {{ providers.length }} 已启用
            </span>
            <UiButton 
              variant="outline" 
              size="sm" 
              :loading="providersLoading" 
              @click="loadProviders"
            >
              <RefreshCw class="h-4 w-4" />
            </UiButton>
          </div>
        </div>
        
        <div class="space-y-4">
          <ProviderSettingsCard
            v-for="providerConfig in providerConfigsList"
            :key="providerConfig.name"
            :provider="providerConfig"
            :saving="savingProviders[providerConfig.name] || false"
            @save="handleSaveProvider"
            @toggle="handleToggleProvider"
          />
        </div>
      </div>

      <!-- Provider Loading State -->
      <div v-else-if="providersLoading" class="flex items-center justify-center py-8">
        <RefreshCw class="h-6 w-6 animate-spin text-muted-foreground" />
        <span class="ml-2 text-muted-foreground">加载 Provider 配置...</span>
      </div>

      <!-- 配置提示 -->
      <div class="mt-8 rounded border border-blue-300 bg-blue-50 px-4 py-3">
        <div class="text-xs text-gray-800 leading-relaxed">
          <div class="text-base font-medium text-gray-900 mb-2.5">部分说明</div>
          <div class="space-y-1.5">
            <div><span class="font-medium">X Statsig ID：</span>反机器人验证参数。开启"动态 Statsig ID"后会自动生成，固定值将被忽略；关闭则使用上方设置的固定值</div>
            <div><span class="font-medium">动态 Statsig：</span>开启后每次请求自动生成新的 x-statsig-id，增强请求多样性，推荐开启</div>
            <div><span class="font-medium">服务网址：</span>图片/视频链接返回时需要拼接您的服务网址（如 https://yourdomain.com），若您不使用视频功能且图片使用Base64模式则可留空</div>
            <div><span class="font-medium">代理设置：</span>服务代理用于访问Grok API和上传图片；缓存代理专门用于下载图片和视频缓存。若仅设置服务代理，缓存将使用相同的代理；若都设置，则分别使用不同的代理</div>
            <div><span class="font-medium">请求 403：</span>通常是被 CF 拦截了，可采用以下办法之一：1. 更换服务器IP ｜ 2. 配置代理IP ｜ 3.在服务器中访问 grok.com 通过 CF 验证后 F12 获取 cf_clearance</div>
          </div>
        </div>
      </div>
    </template>
      </div>
    </main>
  </div>
</template>
