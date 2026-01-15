<script setup lang="ts">
/**
 * CredentialTable - 凭证表格组件
 * Requirements: 3.2, 3.5, 3.6, 12.4, 4.1, 4.2, 4.3 - 表格展示、选择、内联编辑、Provider 列、OAuth 凭证显示
 */
import { ref, computed } from 'vue'
import type { Credential, ProviderName, TokenStatus } from '@/types'
import { computeTokenStatus } from '@/types'
import UiButton from '@/components/ui/Button.vue'
import UiInput from '@/components/ui/Input.vue'
import { Check, X, Edit2, Play, Copy, Trash2, RefreshCw, Power, Database } from 'lucide-vue-next'
import { toast } from '@/composables/useToast'
import { refreshOAuthToken } from '@/api/credentials'

export interface CredentialTableProps {
  /** 凭证列表 */
  credentials: Credential[]
  /** 已选中的凭证 */
  selectedCredentials: string[]
  /** 是否加载中 */
  loading?: boolean
  /** 所有可用标签 */
  allTags?: string[]
}

const props = withDefaults(defineProps<CredentialTableProps>(), {
  loading: false,
  allTags: () => []
})

const emit = defineEmits<{
  'toggle-selection': [credential: string]
  'select-all': [selected: boolean]
  'edit-credential': [data: { credential: string; credentialType: string; provider: string; newCredential?: string; tags?: string[]; note?: string; account?: string; status?: string }]
  'test-credential': [credential: string, credentialType: string, provider: string]
  'delete-credential': [credential: string, credentialType: string]
  'refresh-token': [credential: string]
  'toggle-status': [credential: string, credentialType: string, provider: string, currentStatus: string]
  'toggle-status': [credential: string, credentialType: string, provider: string, currentStatus: string]
  'toggle-cache': [credential: string, credentialType: string, provider: string, cacheEnabled: boolean, cache_ttl_seconds?: number]
}>()

// 编辑模态框状态
const showEditModal = ref(false)
const editingCredential = ref<Credential | null>(null)
const editCredentialValue = ref('')
const editTagsValue = ref('')
const editNoteValue = ref('')
const editAccountValue = ref('')
const editCacheEnabled = ref(false)
const editCacheTtl = ref(3600)

// OAuth Token 刷新状态
const refreshingTokens = ref<Set<string>>(new Set())

const allSelected = computed(() => {
  if (props.credentials.length === 0) return false
  return props.credentials.every(c => props.selectedCredentials.includes(c.credential))
})

const someSelected = computed(() => {
  return props.selectedCredentials.length > 0 && !allSelected.value
})

function toggleSelectAll() {
  emit('select-all', !allSelected.value)
}

function toggleSelection(credential: string) {
  emit('toggle-selection', credential)
}

function isSelected(credential: string): boolean {
  return props.selectedCredentials.includes(credential)
}

// 打开编辑模态框
function openEditModal(credential: Credential) {
  editingCredential.value = credential
  editCredentialValue.value = credential.credential
  editTagsValue.value = credential.tags.join(', ')
  editNoteValue.value = credential.note
  editAccountValue.value = credential.account || ''
  editCacheEnabled.value = credential.cache_enabled || false
  editCacheTtl.value = credential.cache_ttl_seconds || 3600
  showEditModal.value = true
}

// 关闭编辑模态框
function closeEditModal() {
  showEditModal.value = false
  editingCredential.value = null
  editCredentialValue.value = ''
  editTagsValue.value = ''
  editNoteValue.value = ''
  editAccountValue.value = ''
}

// 添加标签到输入框
function addTagToInput(tag: string) {
  const currentTags = editTagsValue.value
    .split(',')
    .map(t => t.trim())
    .filter(t => t.length > 0)
  if (!currentTags.includes(tag)) {
    currentTags.push(tag)
    editTagsValue.value = currentTags.join(', ')
  }
}

// 保存编辑
function saveEdit() {
  if (!editingCredential.value) return
  
  const tags = editTagsValue.value
    .split(',')
    .map(t => t.trim())
    .filter(t => t.length > 0)
  
  const provider = editingCredential.value.provider
  const newCredentialValue = editCredentialValue.value.trim()
  
  // 构建编辑数据
  const editData: { 
    credential: string
    credentialType: string
    provider: string
    newCredential?: string
    tags?: string[]
    note?: string
    newCredential?: string
    tags?: string[]
    note?: string
    account?: string
    cache_enabled?: boolean
    cache_ttl_seconds?: number
  } = {
    credential: editingCredential.value.credential,
    credentialType: editingCredential.value.credential_type,
    provider: provider
  }
  
  // 检查凭证值是否有变化
  if (newCredentialValue && newCredentialValue !== editingCredential.value.credential) {
    editData.newCredential = newCredentialValue
  }
  
  // 检查标签是否有变化
  const originalTags = editingCredential.value.tags.join(', ')
  if (editTagsValue.value !== originalTags) {
    editData.tags = tags
  }
  
  // 检查备注是否有变化
  if (editNoteValue.value !== editingCredential.value.note) {
    editData.note = editNoteValue.value
  }
  
  // 检查账号是否有变化
  if (editAccountValue.value !== (editingCredential.value.account || '')) {
    editData.account = editAccountValue.value
  }

  // 检查缓存设置是否有变化
  if (provider === 'vertex-gemini') {
    const originalEnabled = editingCredential.value.cache_enabled || false
    const originalTtl = editingCredential.value.cache_ttl_seconds
    
    if (editCacheEnabled.value !== originalEnabled || (editCacheEnabled.value && editCacheTtl.value !== originalTtl)) {
      editData.cache_enabled = editCacheEnabled.value
      if (editCacheEnabled.value) {
        editData.cache_ttl_seconds = editCacheTtl.value
      }
    }
  }
  
  // 发送统一编辑事件
  emit('edit-credential', editData)
  
  closeEditModal()
}

// 测试凭证
function testCredential(credential: Credential) {
  emit('test-credential', credential.credential, credential.credential_type, credential.provider)
}

// 删除凭证
function deleteCredential(credential: Credential) {
  if (confirm('确定要删除这个凭证吗?')) {
    emit('delete-credential', credential.credential, credential.credential_type)
  }
}

// 切换禁用/启用状态
function toggleStatus(credential: Credential) {
  emit('toggle-status', credential.credential, credential.credential_type, credential.provider, credential.status)
}

// 切换缓存启用状态
function getCacheValue(credential: Credential) {
  if (!credential.cache_enabled) return 0
  return credential.cache_ttl_seconds || 3600
}

function updateCache(credential: Credential, event: Event) {
  const target = event.target as HTMLSelectElement
  const value = parseInt(target.value)
  const enabled = value > 0
  const ttl = value > 0 ? value : undefined
  
  emit('toggle-cache', credential.credential, credential.credential_type, credential.provider, enabled, ttl)
}

// 复制凭证
async function copyCredential(credentialValue: string) {
  try {
    await navigator.clipboard.writeText(credentialValue)
    toast.success('凭证已复制到剪贴板')
  } catch {
    toast.error('复制失败')
  }
}

// 格式化时间
function formatTime(timestamp: number | null): string {
  if (!timestamp) return '-'
  // 后端返回的是毫秒级时间戳，直接使用
  return new Date(timestamp).toLocaleString('zh-CN', {
    dateStyle: 'short',
    timeStyle: 'short'
  })
}

function getStatusClass(status: string): string {
  switch (status) {
    case '正常':
      return 'bg-green-50 text-green-700 border-green-200'
    case '未使用':
      return 'bg-muted text-muted-foreground'
    case '限流中':
      return 'bg-orange-50 text-orange-700 border-orange-200'
    case '失效':
      return 'bg-destructive/10 text-destructive border-destructive/20'
    case '已禁用':
      return 'bg-red-50 text-red-700 border-red-200'
    default:
      return 'bg-muted text-muted-foreground'
  }
}

// 类型样式
function getTypeClass(credentialType: string): string {
  return credentialType === 'ssoSuper' 
    ? 'bg-purple-50 text-purple-700 border-purple-200' 
    : credentialType === 'keys'
    ? 'bg-green-50 text-green-700 border-green-200'
    : credentialType === 'oauth'
    ? 'bg-indigo-50 text-indigo-700 border-indigo-200'
    : credentialType === 'claude-web'
    ? 'bg-amber-50 text-amber-700 border-amber-200'
    : 'bg-blue-50 text-blue-700 border-blue-200'
}

// Provider 样式
function getProviderClass(provider: ProviderName): string {
  switch (provider) {
    case 'grok':
      return 'bg-orange-50 text-orange-700 border-orange-200'
    case 'openai':
      return 'bg-emerald-50 text-emerald-700 border-emerald-200'
    case 'claude':
      return 'bg-amber-50 text-amber-700 border-amber-200'
    case 'gemini':
      return 'bg-blue-50 text-blue-700 border-blue-200'
    default:
      return 'bg-muted text-muted-foreground'
  }
}

// Provider 显示名称
function getProviderDisplayName(provider: ProviderName): string {
  const displayNames: Record<ProviderName, string> = {
    grok: 'Grok',
    openai: 'OpenAI',
    claude: 'Claude',
    gemini: 'Gemini',
    kiro: 'Kiro'
  }
  return displayNames[provider] || provider
}

// 类型显示名称
function getTypeDisplayName(credentialType: string): string {
  switch (credentialType) {
    case 'ssoSuper':
      return 'SuperSSO'
    case 'sso':
      return 'SSO'
    case 'keys':
      return 'API Key'
    case 'oauth':
      return 'OAuth'
    case 'oauth-cli':
      return 'OAuth CLI'
    case 'oauth-web':
      return 'OAuth Web'
    case 'oauth-web-b':
      return 'OAuth Web 商业版'
    case 'oauth-web-c':
      return 'OAuth Web 消费者版'
    case 'kiro':
      return 'Kiro'
    case 'claude-web':
      return 'Web (Session)'
    default:
      return credentialType
  }
}

// 获取 OAuth 凭证的 Token 状态
function getOAuthTokenStatus(credential: Credential): TokenStatus {
  if (credential.credential_type !== 'oauth') {
    return 'unknown'
  }
  return computeTokenStatus(credential.oauth_info?.expires_at)
}

// Token 状态样式
function getTokenStatusClass(status: TokenStatus): string {
  switch (status) {
    case 'valid':
      return 'bg-green-50 text-green-700 border-green-200'
    case 'expiring':
      return 'bg-orange-50 text-orange-700 border-orange-200'
    case 'expired':
      return 'bg-destructive/10 text-destructive border-destructive/20'
    default:
      return 'bg-muted text-muted-foreground'
  }
}

// Token 状态显示名称
function getTokenStatusDisplayName(status: any): string {
  switch (status) {
    case 'valid':
      return '有效'
    case 'expiring':
      return '即将过期'
    case 'expired':
      return '已过期'
    default:
      return '未知'
  }
}

// 刷新 OAuth Token
async function handleRefreshToken(credential: Credential) {
  if (credential.credential_type !== 'oauth') return
  
  const credentialKey = credential.credential
  if (refreshingTokens.value.has(credentialKey)) return
  
  refreshingTokens.value.add(credentialKey)
  
  try {
    const response = await refreshOAuthToken(credentialKey)
    if (response.success) {
      toast.success('Token 刷新成功')
      emit('refresh-token', credentialKey)
    } else {
      toast.error(response.message || 'Token 刷新失败')
    }
  } catch (error: any) {
    toast.error(error?.response?.data?.detail?.error || 'Token 刷新失败')
  } finally {
    refreshingTokens.value.delete(credentialKey)
  }
}

// 检查是否正在刷新
function isRefreshing(credentialKey: string): boolean {
  return refreshingTokens.value.has(credentialKey)
}

// 截断凭证显示
function truncateCredential(credential: string): string {
  if (credential.length <= 30) return credential
  return `${credential.slice(0, 30)}...`
}
</script>

<template>
  <div class="rounded-lg border border-border overflow-hidden">
    <div class="overflow-x-auto">
      <table class="w-full text-sm">
        <thead class="bg-muted/50">
          <tr class="border-b border-border">
            <th class="h-10 px-3 text-left align-middle font-medium w-12">
              <input
                type="checkbox"
                :checked="allSelected"
                :indeterminate="someSelected"
                class="h-3.5 w-3.5 rounded border border-input focus:ring-1 focus:ring-ring"
                @change="toggleSelectAll"
              />
            </th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-72">凭证</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-20">Provider</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-20">类型</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-28">账号</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-20">状态</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-20">Token</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-20">普通</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-20">高级</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-32">标签</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-40">备注</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-32">创建时间</th>
            <th class="h-10 px-3 text-center align-middle text-sm font-medium text-muted-foreground w-32">操作</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-border">
          <!-- Loading state -->
          <tr v-if="loading">
            <td colspan="13" class="px-4 py-8 text-center text-muted-foreground">
              <div class="flex items-center justify-center gap-2">
                <div class="h-4 w-4 animate-spin rounded-full border-2 border-primary border-t-transparent" />
                <span>加载中...</span>
              </div>
            </td>
          </tr>
          <!-- Empty state -->
          <tr v-else-if="credentials.length === 0">
            <td colspan="13" class="px-4 py-8 text-center text-muted-foreground">
              暂无凭证数据
            </td>
          </tr>
          <!-- Credential rows -->
          <tr
            v-else
            v-for="credential in credentials"
            :key="credential.credential"
            class="transition-colors hover:bg-muted/30"
          >
            <td class="py-2.5 px-3 align-middle w-12">
              <input
                type="checkbox"
                :checked="isSelected(credential.credential)"
                class="h-3.5 w-3.5 rounded border border-input focus:ring-1 focus:ring-ring"
                @change="toggleSelection(credential.credential)"
              />
            </td>
            <td class="py-2.5 px-3 align-middle w-80">
              <div class="flex items-center gap-2">
                <span class="font-mono text-xs">{{ truncateCredential(credential.credential) }}</span>
                <button
                  @click="copyCredential(credential.credential)"
                  class="inline-flex items-center justify-center rounded-md transition-colors hover:bg-accent h-6 w-6"
                  title="复制完整凭证"
                >
                  <Copy class="h-3 w-3 text-muted-foreground" />
                </button>
              </div>
            </td>
            <td class="py-2.5 px-3 align-middle w-20">
              <span
                :class="[
                  'inline-flex items-center rounded-full px-1.5 py-0.5 text-xs font-medium border',
                  getProviderClass(credential.provider)
                ]"
              >
                {{ getProviderDisplayName(credential.provider) }}
              </span>
            </td>
            <td class="py-2.5 px-3 align-middle w-20">
              <span
                :class="[
                  'inline-flex items-center rounded-full px-1.5 py-0.5 text-xs font-medium border',
                  getTypeClass(credential.credential_type)
                ]"
              >
                {{ getTypeDisplayName(credential.credential_type) }}
              </span>
            </td>
            <td class="py-2.5 px-3 align-middle w-28">
              <span 
                v-if="credential.account" 
                class="text-xs text-gray-700" 
                :title="credential.account"
              >
                {{ credential.account.length > 15 ? credential.account.substring(0, 15) + '...' : credential.account }}
              </span>
              <span v-else class="text-xs text-muted-foreground">-</span>
            </td>
            <td class="py-2.5 px-3 align-middle w-20">
              <span
                :class="[
                  'inline-flex items-center rounded-full px-1.5 py-0.5 text-xs font-medium border',
                  getStatusClass(credential.status)
                ]"
              >
                {{ credential.status }}
              </span>
            </td>
            <td class="py-2.5 px-3 align-middle w-20">
              <!-- Token 状态 - 仅 OAuth 凭证显示 -->
              <span
                v-if="credential.credential_type === 'oauth'"
                :class="[
                  'inline-flex items-center rounded-full px-1.5 py-0.5 text-xs font-medium border',
                  getTokenStatusClass(getOAuthTokenStatus(credential))
                ]"
              >
                {{ getTokenStatusDisplayName(getOAuthTokenStatus(credential)) }}
              </span>
              <span v-else class="text-xs text-muted-foreground">-</span>
            </td>
            <td class="py-2.5 px-3 align-middle w-20 text-xs tabular-nums">
              {{ credential.remaining_queries === -1 ? '-' : credential.remaining_queries }}
            </td>
            <td class="py-2.5 px-3 align-middle w-20 text-xs tabular-nums">
              {{ credential.heavy_remaining_queries === -1 ? '-' : credential.heavy_remaining_queries }}
            </td>
            <td class="py-2.5 px-3 align-middle w-32">
              <div class="flex flex-wrap gap-1">
                <span
                  v-for="tag in credential.tags"
                  :key="tag"
                  class="inline-flex items-center rounded px-1.5 py-0.5 text-xs bg-gray-100 text-gray-700"
                >
                  {{ tag }}
                </span>
                <span v-if="credential.tags.length === 0" class="text-xs text-muted-foreground">-</span>
              </div>
            </td>
            <td class="py-2.5 px-3 align-middle w-40">
              <span 
                v-if="credential.note" 
                class="text-xs text-gray-700" 
                :title="credential.note"
              >
                {{ credential.note.length > 20 ? credential.note.substring(0, 20) + '...' : credential.note }}
              </span>
              <span v-else class="text-xs text-muted-foreground">-</span>
            </td>
            <td class="py-2.5 px-3 align-middle w-32 text-xs text-muted-foreground">
              {{ formatTime(credential.created_time) }}
            </td>
            <td class="py-2.5 px-3 align-middle text-right w-32">
              <div class="flex items-center justify-end gap-1">
                <!-- 刷新 Token 按钮 - 仅 OAuth 凭证显示 -->
                <button
                  v-if="credential.credential_type === 'oauth'"
                  @click="handleRefreshToken(credential)"
                  :disabled="isRefreshing(credential.credential)"
                  class="inline-flex items-center justify-center rounded-md text-xs font-medium transition-colors hover:bg-indigo-50 hover:text-indigo-700 h-7 w-7 disabled:opacity-50 disabled:cursor-not-allowed"
                  title="刷新 Token"
                >
                  <RefreshCw 
                    class="h-3.5 w-3.5" 
                    :class="{ 'animate-spin': isRefreshing(credential.credential) }"
                  />
                </button>
                <!-- 缓存控制 - 仅 Vertex Gemini 凭证显示 -->
                <select
                  v-if="credential.provider === 'vertex-gemini'"
                  :value="getCacheValue(credential)"
                  @change="updateCache(credential, $event)"
                  class="h-7 w-[88px] text-xs rounded-md border bg-background px-1 py-0 focus:outline-none focus:ring-1 focus:ring-ring cursor-pointer"
                  :class="credential.cache_enabled ? 'text-green-600 border-green-200 bg-green-50' : 'text-gray-400 border-input'"
                  title="缓存设置"
                >
                  <option :value="0">未启用</option>
                  <option :value="300">5 分钟</option>
                  <option :value="3600">1 小时</option>
                </select>
                <button
                  @click="testCredential(credential)"
                  class="inline-flex items-center justify-center rounded-md text-xs font-medium transition-colors hover:bg-blue-50 hover:text-blue-700 h-7 w-7"
                  title="测试凭证"
                >
                  <Play class="h-3.5 w-3.5" />
                </button>
                <button
                  @click="openEditModal(credential)"
                  class="inline-flex items-center justify-center rounded-md text-xs font-medium transition-colors hover:bg-accent hover:text-accent-foreground h-7 w-7"
                  title="编辑信息"
                >
                  <Edit2 class="h-3.5 w-3.5" />
                </button>
                <button
                  @click="toggleStatus(credential)"
                  class="inline-flex items-center justify-center rounded-md text-xs font-medium transition-colors h-7 w-7"
                  :class="credential.status === '已禁用' ? 'text-red-500 hover:bg-green-50 hover:text-green-600' : 'text-gray-400 hover:bg-red-50 hover:text-red-600'"
                  :title="credential.status === '已禁用' ? '启用凭证' : '禁用凭证'"
                >
                  <Power class="h-3.5 w-3.5" />
                </button>
                <button
                  @click="deleteCredential(credential)"
                  class="inline-flex items-center justify-center rounded-md text-xs font-medium transition-colors hover:bg-destructive/10 hover:text-destructive h-7 w-7"
                  title="删除"
                >
                  <Trash2 class="h-3.5 w-3.5" />
                </button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>

  <!-- 编辑模态框 -->
  <Teleport to="body">
    <div
      v-if="showEditModal"
      class="fixed inset-0 z-50 bg-black/80 flex items-center justify-center p-4"
      @click.self="closeEditModal"
    >
      <div class="bg-background rounded-lg border border-border w-full max-w-md shadow-xl">
        <div class="flex items-center justify-between p-5 border-b border-border">
          <h3 class="text-lg font-semibold">编辑凭证信息</h3>
          <button @click="closeEditModal" class="text-muted-foreground hover:text-foreground transition-colors">
            <X class="h-4 w-4" />
          </button>
        </div>
        <div class="p-5 space-y-4">
          <div class="space-y-2">
            <label class="text-sm font-medium text-muted-foreground">凭证</label>
            <textarea
              v-model="editCredentialValue"
              rows="3"
              class="flex w-full rounded-md border border-input bg-background px-3 py-2 text-xs font-mono ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 resize-none"
              placeholder="输入凭证值"
            />
            <p class="text-xs text-muted-foreground">修改凭证值会保留原有的标签和备注</p>
          </div>
          <div class="space-y-2">
            <label class="text-sm font-medium text-muted-foreground">标签 <span class="text-muted-foreground">(用逗号分隔)</span></label>
            <UiInput
              v-model="editTagsValue"
              placeholder="输入标签，用逗号分隔"
            />
            <div v-if="allTags.length > 0" class="space-y-1">
              <div class="text-xs text-muted-foreground">常用标签:</div>
              <div class="flex flex-wrap gap-1">
                <button
                  v-for="tag in allTags"
                  :key="tag"
                  @click="addTagToInput(tag)"
                  class="inline-flex items-center rounded px-2 py-1 text-xs bg-muted hover:bg-accent transition-colors"
                >
                  {{ tag }}
                </button>
              </div>
            </div>
          </div>
          <div class="space-y-2">
            <label class="text-sm font-medium text-muted-foreground">备注</label>
            <UiInput
              v-model="editNoteValue"
              placeholder="输入备注信息"
            />
          </div>
          <div class="space-y-2">
            <label class="text-sm font-medium text-muted-foreground">账号</label>
            <UiInput
              v-model="editAccountValue"
              placeholder="输入凭证来源账号"
            />
          </div>
          <div v-if="editingCredential?.provider === 'vertex-gemini'" class="space-y-2">
            <label class="text-sm font-medium text-muted-foreground">Vertex AI 缓存</label>
            <div class="flex items-center gap-4 bg-muted/30 p-3 rounded-md border border-border">
              <label class="flex items-center gap-2 cursor-pointer">
                <input 
                  type="checkbox" 
                  v-model="editCacheEnabled"
                  class="h-4 w-4 rounded border-input text-primary focus:ring-ring"
                > 
                <span class="text-sm">启用缓存</span>
              </label>
              
              <select 
                v-if="editCacheEnabled"
                v-model="editCacheTtl"
                class="flex h-8 w-32 items-center justify-between rounded-md border border-input bg-background px-3 py-1 text-sm ring-offset-background placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <option :value="300">5 分钟</option>
                <option :value="3600">1 小时</option>
              </select>
            </div>
          </div>
        </div>
        <div class="flex justify-end gap-2 p-5 border-t border-border">
          <UiButton variant="outline" @click="closeEditModal">取消</UiButton>
          <UiButton @click="saveEdit">保存</UiButton>
        </div>
      </div>
    </div>
  </Teleport>
</template>
