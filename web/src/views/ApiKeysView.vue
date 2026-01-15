<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import {
  KeyRound,
  Plus,
  RefreshCw,
  Search,
  Trash2,
  Copy,
  Check,
  Shield,
  AlertCircle,
  Server,
  Database
} from 'lucide-vue-next'
import AppHeader from '@/components/layout/AppHeader.vue'
import { apikeysApi, type ApiKey } from '@/api/apikeys'
import { getCredentials, type Credential } from '@/api/credentials'
import { getProviderConfigs, type ProviderConfig } from '@/api/providers'
import { toast } from '@/composables/useToast'
import type { ProviderName } from '@/types'

// State
const loading = ref(false)
const apiKeys = ref<ApiKey[]>([])
const credentials = ref<Credential[]>([])
const allProviders = ref<ProviderConfig[]>([]) // 从数据库加载的供应商列表
const searchQuery = ref('')

// Create Modal State
const showCreateModal = ref(false)
const createForm = ref({
  name: '',
  selectedProviders: [] as ProviderName[],
  selectedCredentials: [] as string[],
  cacheTtl: 0  // 0=未启用, 300=5分钟, 3600=1小时
})
const creating = ref(false)

// 根据选中的供应商过滤凭证列表（排除已禁用和失效的凭证）
const filteredCredentials = computed(() => {
  // 先过滤掉已禁用和失效的凭证
  const activeCredentials = credentials.value.filter(c => 
    c.status !== '已禁用' && c.status !== '失效'
  )
  
  if (createForm.value.selectedProviders.length === 0) {
    return activeCredentials
  }
  return activeCredentials.filter(c =>
    createForm.value.selectedProviders.includes(c.provider as ProviderName)
  )
})

// 获取可用的供应商（根据凭证过滤，如果没有凭证则显示全部）
const availableProviders = computed(() => {
  // 默认供应商列表（作为降级方案）
  const DEFAULT_PROVIDERS = [
    { value: 'grok' as ProviderName, label: 'xAI (Grok)' },
    { value: 'openai' as ProviderName, label: 'OpenAI' },
    { value: 'claude' as ProviderName, label: 'Anthropic' },
    { value: 'gemini' as ProviderName, label: 'Google AI' },
    { value: 'kiro' as ProviderName, label: 'Kiro (AWS)' },
    { value: 'vertex-gemini' as ProviderName, label: 'Vertex AI' }
  ]

  // 如果没有从数据库加载到供应商，使用默认列表
  if (allProviders.value.length === 0) {
    return DEFAULT_PROVIDERS
  }
  // 返回所有启用的供应商
  return allProviders.value
    .filter(p => p.status === 'active')
    .map(p => ({
      value: p.provider_key as ProviderName,
      label: p.display_name
    }))
})

// 切换供应商选择
const toggleProvider = (provider: ProviderName) => {
  const idx = createForm.value.selectedProviders.indexOf(provider)
  if (idx > -1) {
    createForm.value.selectedProviders.splice(idx, 1)
    // 移除该供应商下已选的凭证
    createForm.value.selectedCredentials = createForm.value.selectedCredentials.filter(c => {
      const cred = credentials.value.find(cr => cr.credential === c)
      return cred && cred.provider !== provider
    })
  } else {
    createForm.value.selectedProviders.push(provider)
  }
}

// 获取供应商显示名称
const getProviderLabel = (provider: ProviderName): string => {
  const found = allProviders.value.find(p => p.provider_key === provider)
  return found?.display_name || provider
}

// Utils
const formatDate = (dateStr: string) => {
  return new Date(dateStr).toLocaleString()
}

const copyToClipboard = async (text: string) => {
  try {
    await navigator.clipboard.writeText(text)
    toast.success('复制成功')
  } catch (err) {
    console.error('Failed to copy', err)
    toast.error('复制失败')
  }
}

// Actions
const fetchData = async () => {
  loading.value = true
  try {
    const [keys, creds, providerList] = await Promise.all([
      apikeysApi.getAll(),
      getCredentials(),
      getProviderConfigs('active').catch(() => [])
    ])
    apiKeys.value = keys
    credentials.value = creds
    allProviders.value = providerList
  } catch (error) {
    console.error('Failed to fetch data:', error)
  } finally {
    loading.value = false
  }
}

const handleCreate = async () => {
  if (!createForm.value.name) return

  creating.value = true
  try {
    await apikeysApi.create({
      name: createForm.value.name,
      // 只有选择了供应商才传 allowed_providers
      allowed_providers: createForm.value.selectedProviders.length > 0
        ? createForm.value.selectedProviders
        : undefined,
      // 只有选择了具体凭证才传 allowed_credentials
      allowed_credentials: createForm.value.selectedCredentials.length > 0
        ? createForm.value.selectedCredentials
        : undefined,
      cache_enabled: createForm.value.cacheTtl > 0,
      cache_ttl_seconds: createForm.value.cacheTtl > 0 ? createForm.value.cacheTtl : undefined
    })
    showCreateModal.value = false
    createForm.value = { name: '', selectedProviders: [], selectedCredentials: [], cacheTtl: 0 }
    await fetchData()
  } catch (error) {
    console.error('Failed to create key:', error)
  } finally {
    creating.value = false
  }
}

const handleDelete = async (key: string) => {
  if (!confirm('确定要删除这个 API Key 吗？此操作无法撤销。')) return
  
  try {
    await apikeysApi.delete(key)
    await fetchData()
  } catch (error) {
    console.error('Failed to delete key:', error)
  }
}

const toggleStatus = async (apiKey: ApiKey) => {
  try {
    await apikeysApi.toggleStatus(apiKey.key, apiKey.status)
    await fetchData()
  } catch (error) {
    console.error('Failed to toggle status:', error)
  }
}

const updateCacheSettings = async (apiKey: ApiKey, event: Event) => {
  const target = event.target as HTMLSelectElement
  const value = parseInt(target.value)
  const enabled = value > 0
  const ttl = value > 0 ? value : undefined
  
  try {
    await apikeysApi.updateCache(apiKey.key, enabled, ttl)
    toast.success(enabled ? `已启用缓存 (${value === 300 ? '5分钟' : '1小时'})` : '已禁用缓存')
    await fetchData()
  } catch (error) {
    console.error('Failed to update cache:', error)
    toast.error('更新缓存设置失败')
  }
}

const getCredentialName = (key: string) => {
  const cred = credentials.value.find(c => c.credential === key)
  if (cred) {
      return `${cred.provider}/${cred.credential_type} (${cred.credential.substring(0, 8)}...)`
  }
  return key.substring(0, 12) + '...'
}

onMounted(() => {
  fetchData()
})
</script>

<template>
  <div class="min-h-screen bg-background">
    <AppHeader />

    <main class="container mx-auto px-4 py-8 max-w-7xl">
      <!-- Header -->
      <div class="flex flex-col md:flex-row md:items-center justify-between gap-4 mb-8">
        <div>
          <h1 class="text-2xl font-bold tracking-tight">秘钥管理 (API Keys)</h1>
          <p class="text-muted-foreground mt-1">
            生成用于对外分发的 API Key，并配置其允许使用的内部凭证。
          </p>
        </div>
        <div class="flex items-center gap-2">
          <button
            @click="fetchData"
            class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors h-9 w-9 border border-input hover:bg-accent hover:text-accent-foreground"
            :disabled="loading"
          >
            <RefreshCw class="h-4 w-4" :class="{ 'animate-spin': loading }" />
          </button>
          <button
            @click="showCreateModal = true"
            class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors h-9 px-4 py-2 bg-primary text-primary-foreground hover:bg-primary/90 shadow"
          >
            <Plus class="h-4 w-4 mr-2" />
            新建秘钥
          </button>
        </div>
      </div>

      <!-- Content -->
      <div class="space-y-4">
        <!-- Search (Optional placeholder for future) -->
        <!-- <div class="relative">
          <Search class="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
          <input
            v-model="searchQuery"
            type="text"
            placeholder="搜索 Key 或备注..."
            class="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 pl-9 text-sm ring-offset-background file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 max-w-sm"
          />
        </div> -->

        <!-- List -->
        <div class="rounded-md border bg-card text-card-foreground shadow-sm">
          <div class="relative w-full overflow-auto">
            <table class="w-full caption-bottom text-sm">
              <thead class="[&_tr]:border-b">
                <tr class="border-b transition-colors hover:bg-muted/50 data-[state=selected]:bg-muted">
                  <th class="h-12 px-4 text-left align-middle font-medium text-muted-foreground">名称/备注</th>
                  <th class="h-12 px-4 text-left align-middle font-medium text-muted-foreground">API Key</th>
                  <th class="h-12 px-4 text-left align-middle font-medium text-muted-foreground">允许凭证</th>
                  <th class="h-12 px-4 text-left align-middle font-medium text-muted-foreground">缓存</th>
                  <th class="h-12 px-4 text-left align-middle font-medium text-muted-foreground">状态</th>
                  <th class="h-12 px-4 text-left align-middle font-medium text-muted-foreground">创建时间</th>
                  <th class="h-12 px-4 text-right align-middle font-medium text-muted-foreground">操作</th>
                </tr>
              </thead>
              <tbody class="[&_tr:last-child]:border-0">
                <tr v-if="loading && apiKeys.length === 0">
                    <td colspan="7" class="p-8 text-center text-muted-foreground">加载中...</td>
                </tr>
                <tr v-else-if="apiKeys.length === 0">
                    <td colspan="7" class="p-8 text-center text-muted-foreground">暂无 API Key</td>
                </tr>
                <tr
                  v-for="key in apiKeys"
                  :key="key.key"
                  class="border-b transition-colors hover:bg-muted/50 data-[state=selected]:bg-muted"
                >
                  <td class="p-4 align-middle font-medium">{{ key.name }}</td>
                  <td class="p-4 align-middle font-mono text-xs">
                    <div class="flex items-center gap-2">
                        <span>{{ key.key.substring(0, 12) }}...</span>
                        <button class="text-muted-foreground hover:text-foreground" @click="copyToClipboard(key.key)">
                            <Copy class="h-3 w-3" />
                        </button>
                    </div>
                  </td>
                  <td class="p-4 align-middle">
                    <div class="flex flex-wrap gap-1">
                        <!-- 全部可用 -->
                        <span
                          v-if="(!key.allowed_providers || key.allowed_providers.length === 0) && (!key.allowed_credentials || key.allowed_credentials.length === 0)"
                          class="inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold border-transparent bg-secondary text-secondary-foreground"
                        >
                            全部可用
                        </span>
                        <!-- 供应商级别绑定 -->
                        <template v-if="key.allowed_providers && key.allowed_providers.length > 0">
                          <span
                            v-for="provider in key.allowed_providers.slice(0, 3)"
                            :key="provider"
                            class="inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold border-transparent bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300"
                          >
                            <Server class="h-3 w-3" />
                            {{ getProviderLabel(provider) }}
                          </span>
                          <span v-if="key.allowed_providers.length > 3" class="text-xs text-muted-foreground select-none">
                            +{{ key.allowed_providers.length - 3 }} 供应商
                          </span>
                        </template>
                        <!-- 凭证级别绑定 -->
                        <template v-if="key.allowed_credentials && key.allowed_credentials.length > 0">
                          <span
                            v-for="cred in key.allowed_credentials.slice(0, 3)"
                            :key="cred"
                            class="inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold border-transparent bg-primary/10 text-primary"
                            :title="cred"
                          >
                            {{ getCredentialName(cred) }}
                          </span>
                          <span v-if="key.allowed_credentials.length > 3" class="text-xs text-muted-foreground select-none">
                            +{{ key.allowed_credentials.length - 3 }} 凭证
                          </span>
                        </template>
                    </div>
                  </td>
                  <td class="p-4 align-middle">
                    <select
                      :value="key.cache_enabled ? (key.cache_ttl_seconds || 3600) : 0"
                      @change="updateCacheSettings(key, $event)"
                      class="h-8 w-[88px] text-xs rounded-md border bg-background px-1 py-0 focus:outline-none focus:ring-1 focus:ring-ring cursor-pointer"
                      :class="key.cache_enabled ? 'text-green-600 border-green-200 bg-green-50' : 'text-gray-400 border-input'"
                      title="缓存设置"
                    >
                      <option :value="0">未启用</option>
                      <option :value="300">5 分钟</option>
                      <option :value="3600">1 小时</option>
                    </select>
                  </td>
                  <td class="p-4 align-middle">
                    <div class="flex items-center gap-2">
                        <span 
                            class="inline-flex items-center rounded-full px-2 py-1 text-xs font-medium ring-1 ring-inset"
                            :class="key.status === 'active' ? 'bg-green-50 text-green-700 ring-green-600/20' : 'bg-red-50 text-red-700 ring-red-600/20'"
                        >
                            {{ key.status === 'active' ? '启用' : '禁用' }}
                        </span>
                        <button 
                            @click="toggleStatus(key)"
                            class="text-xs underline text-muted-foreground hover:text-primary"
                        >
                            {{ key.status === 'active' ? '禁用' : '启用' }}
                        </button>
                    </div>
                  </td>
                  <td class="p-4 align-middle text-muted-foreground">{{ formatDate(key.created_at) }}</td>
                  <td class="p-4 align-middle text-right">
                    <button
                      @click="handleDelete(key.key)"
                      class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors h-8 w-8 text-destructive hover:bg-destructive/10 hover:text-destructive"
                      title="删除"
                    >
                      <Trash2 class="h-4 w-4" />
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </main>

    <!-- Create Modal -->
    <div v-if="showCreateModal" class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div class="bg-card w-full max-w-lg rounded-lg border shadow-lg p-6 space-y-4">
        <h2 class="text-lg font-semibold">新建 API Key</h2>
        
        <div class="space-y-4">
            <div class="space-y-2">
                <label class="text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70">名称 / 备注</label>
                <input
                    v-model="createForm.name"
                    class="flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-sm transition-colors file:border-0 file:bg-transparent file:text-sm file:font-medium placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50"
                    placeholder="例如: 客户A专用"
                />
            </div>

            <!-- 供应商选择（粗粒度） -->
            <div class="space-y-2">
                <label class="text-sm font-medium leading-none">
                    绑定供应商 (可选)
                </label>
                <p class="text-xs text-muted-foreground">选择供应商后，该 Key 可以使用该供应商下的所有凭证。</p>

                <div class="flex flex-wrap gap-2">
                    <button
                        v-for="provider in availableProviders"
                        :key="provider.value"
                        type="button"
                        @click="toggleProvider(provider.value)"
                        class="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium border transition-colors"
                        :class="createForm.selectedProviders.includes(provider.value)
                            ? 'bg-blue-100 text-blue-700 border-blue-300 dark:bg-blue-900/30 dark:text-blue-300 dark:border-blue-700'
                            : 'bg-muted text-muted-foreground border-transparent hover:bg-accent'"
                    >
                        <Server class="h-3 w-3" />
                        {{ provider.label }}
                        <Check v-if="createForm.selectedProviders.includes(provider.value)" class="h-3 w-3" />
                    </button>
                </div>
                <p v-if="createForm.selectedProviders.length > 0" class="text-xs text-muted-foreground">
                    已选供应商: {{ createForm.selectedProviders.map(p => getProviderLabel(p)).join(', ') }}
                </p>
            </div>

            <!-- 凭证选择（细粒度，可选） -->
            <div class="space-y-2">
                <label class="text-sm font-medium leading-none">
                    绑定具体凭证 (可选，更精细控制)
                </label>
                <p class="text-xs text-muted-foreground">
                    <template v-if="createForm.selectedProviders.length > 0">
                        当前显示已选供应商下的凭证。如果不选择具体凭证，则可使用所选供应商下的全部凭证。
                    </template>
                    <template v-else>
                        如果不选择任何供应商和凭证，该 Key 将可以使用系统内所有可用凭证（轮询）。
                    </template>
                </p>

                <div class="h-40 overflow-y-auto border rounded-md p-2 space-y-1">
                    <div v-if="filteredCredentials.length === 0" class="text-center text-sm text-muted-foreground py-4">
                        <template v-if="createForm.selectedProviders.length > 0">
                            所选供应商下暂无凭证
                        </template>
                        <template v-else>
                            暂无可用凭证
                        </template>
                    </div>
                    <div
                        v-for="cred in filteredCredentials"
                        :key="cred.credential"
                        class="flex items-start gap-2 p-2 rounded hover:bg-accent/50 cursor-pointer"
                        @click="() => {
                            const idx = createForm.selectedCredentials.indexOf(cred.credential);
                            if (idx > -1) createForm.selectedCredentials.splice(idx, 1);
                            else createForm.selectedCredentials.push(cred.credential);
                        }"
                    >
                        <div class="flex h-5 w-5 items-center justify-center rounded border border-primary" :class="createForm.selectedCredentials.includes(cred.credential) ? 'bg-primary text-primary-foreground' : 'bg-transparent'">
                            <Check v-if="createForm.selectedCredentials.includes(cred.credential)" class="h-3 w-3" />
                        </div>
                        <div class="flex-1 text-sm">
                            <div class="font-medium">{{ getProviderLabel(cred.provider as ProviderName) }} / {{ cred.credential_type }}</div>
                            <div class="text-xs text-muted-foreground truncate" :title="cred.credential">{{ cred.credential }}</div>
                            <div class="text-xs text-muted-foreground" v-if="cred.note">备注: {{ cred.note }}</div>
                        </div>
                    </div>
                </div>
                <p class="text-xs text-right text-muted-foreground">已选凭证: {{ createForm.selectedCredentials.length }} 个</p>
            </div>

            <!-- 缓存设置 -->
            <div class="space-y-2 pt-2 border-t">
                <label class="text-sm font-medium leading-none">上下文缓存 (Context Caching)</label>
                <select 
                    v-model="createForm.cacheTtl"
                    class="flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-sm transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                >
                    <option :value="0">未启用</option>
                    <option :value="300">5 分钟</option>
                    <option :value="3600">1 小时</option>
                </select>
                <p class="text-xs text-muted-foreground">启用后，系统会缓存请求上下文以加速后续请求</p>
            </div>
        </div>

        <div class="flex justify-end gap-2 pt-4">
          <button
            @click="showCreateModal = false"
            class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors h-9 px-4 py-2 border border-input hover:bg-accent hover:text-accent-foreground"
          >
            取消
          </button>
          <button
            @click="handleCreate"
            :disabled="creating || !createForm.name"
            class="inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors h-9 px-4 py-2 bg-primary text-primary-foreground hover:bg-primary/90 shadow disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {{ creating ? '创建中...' : '创建' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
