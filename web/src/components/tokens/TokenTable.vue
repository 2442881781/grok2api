<script setup lang="ts">
/**
 * TokenTable - Token 表格组件
 * Requirements: 3.2, 3.5, 3.6, 12.4 - 表格展示、选择、内联编辑、Provider 列
 */
import { ref, computed } from 'vue'
import type { Token, ProviderName } from '@/types'
import UiButton from '@/components/ui/Button.vue'
import UiInput from '@/components/ui/Input.vue'
import { Check, X, Edit2, Play, Copy, Trash2 } from 'lucide-vue-next'
import { toast } from '@/composables/useToast'

export interface TokenTableProps {
  /** Token 列表 */
  tokens: Token[]
  /** 已选中的 Token */
  selectedTokens: string[]
  /** 是否加载中 */
  loading?: boolean
  /** 所有可用标签 */
  allTags?: string[]
}

const props = withDefaults(defineProps<TokenTableProps>(), {
  loading: false,
  allTags: () => []
})

const emit = defineEmits<{
  'toggle-selection': [token: string]
  'select-all': [selected: boolean]
  'update-tags': [token: string, tokenType: string, tags: string[]]
  'update-note': [token: string, tokenType: string, note: string]
  'update-token': [oldToken: string, newToken: string, tokenType: string]
  'test-token': [token: string, tokenType: string]
  'delete-token': [token: string, tokenType: string]
}>()

// 编辑模态框状态
const showEditModal = ref(false)
const editingToken = ref<Token | null>(null)
const editTokenValue = ref('')
const editTagsValue = ref('')
const editNoteValue = ref('')

const allSelected = computed(() => {
  if (props.tokens.length === 0) return false
  return props.tokens.every(t => props.selectedTokens.includes(t.token))
})

const someSelected = computed(() => {
  return props.selectedTokens.length > 0 && !allSelected.value
})

function toggleSelectAll() {
  emit('select-all', !allSelected.value)
}

function toggleSelection(token: string) {
  emit('toggle-selection', token)
}

function isSelected(token: string): boolean {
  return props.selectedTokens.includes(token)
}

// 打开编辑模态框
function openEditModal(token: Token) {
  editingToken.value = token
  editTokenValue.value = token.token
  editTagsValue.value = token.tags.join(', ')
  editNoteValue.value = token.note
  showEditModal.value = true
}

// 关闭编辑模态框
function closeEditModal() {
  showEditModal.value = false
  editingToken.value = null
  editTokenValue.value = ''
  editTagsValue.value = ''
  editNoteValue.value = ''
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
  if (!editingToken.value) return
  
  const tags = editTagsValue.value
    .split(',')
    .map(t => t.trim())
    .filter(t => t.length > 0)
  
  // 检查 token 值是否有变化
  const newTokenValue = editTokenValue.value.trim()
  if (newTokenValue && newTokenValue !== editingToken.value.token) {
    emit('update-token', editingToken.value.token, newTokenValue, editingToken.value.token_type)
  }
  
  emit('update-tags', editingToken.value.token, editingToken.value.token_type, tags)
  emit('update-note', editingToken.value.token, editingToken.value.token_type, editNoteValue.value)
  
  closeEditModal()
}

// 测试 Token
function testToken(token: Token) {
  emit('test-token', token.token, token.token_type)
}

// 删除 Token
function deleteToken(token: Token) {
  if (confirm('确定要删除这个 Token 吗?')) {
    emit('delete-token', token.token, token.token_type)
  }
}

// 复制 Token
async function copyToken(tokenValue: string) {
  try {
    await navigator.clipboard.writeText(tokenValue)
    toast.success('Token 已复制到剪贴板')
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

// 状态样式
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
    default:
      return 'bg-muted text-muted-foreground'
  }
}

// 类型样式
function getTypeClass(tokenType: string): string {
  return tokenType === 'ssoSuper' 
    ? 'bg-purple-50 text-purple-700 border-purple-200' 
    : tokenType === 'keys'
    ? 'bg-green-50 text-green-700 border-green-200'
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
    gemini: 'Gemini'
  }
  return displayNames[provider] || provider
}

// 类型显示名称
function getTypeDisplayName(tokenType: string): string {
  switch (tokenType) {
    case 'ssoSuper':
      return 'SuperSSO'
    case 'sso':
      return 'SSO'
    case 'keys':
      return 'API Key'
    default:
      return tokenType
  }
}

// 截断 Token 显示
function truncateToken(token: string): string {
  if (token.length <= 30) return token
  return `${token.slice(0, 30)}...`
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
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-72">Token</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-20">Provider</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-20">类型</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-20">状态</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-20">普通</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-20">高级</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-32">标签</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-40">备注</th>
            <th class="h-10 px-3 text-left align-middle text-sm font-medium text-muted-foreground w-32">创建时间</th>
            <th class="h-10 px-3 text-center align-middle text-sm font-medium text-muted-foreground w-28">操作</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-border">
          <!-- Loading state -->
          <tr v-if="loading">
            <td colspan="11" class="px-4 py-8 text-center text-muted-foreground">
              <div class="flex items-center justify-center gap-2">
                <div class="h-4 w-4 animate-spin rounded-full border-2 border-primary border-t-transparent" />
                <span>加载中...</span>
              </div>
            </td>
          </tr>
          <!-- Empty state -->
          <tr v-else-if="tokens.length === 0">
            <td colspan="11" class="px-4 py-8 text-center text-muted-foreground">
              暂无 Token 数据
            </td>
          </tr>
          <!-- Token rows -->
          <tr
            v-else
            v-for="token in tokens"
            :key="token.token"
            class="transition-colors hover:bg-muted/30"
          >
            <td class="py-2.5 px-3 align-middle w-12">
              <input
                type="checkbox"
                :checked="isSelected(token.token)"
                class="h-3.5 w-3.5 rounded border border-input focus:ring-1 focus:ring-ring"
                @change="toggleSelection(token.token)"
              />
            </td>
            <td class="py-2.5 px-3 align-middle w-80">
              <div class="flex items-center gap-2">
                <span class="font-mono text-xs">{{ truncateToken(token.token) }}</span>
                <button
                  @click="copyToken(token.token)"
                  class="inline-flex items-center justify-center rounded-md transition-colors hover:bg-accent h-6 w-6"
                  title="复制完整 Token"
                >
                  <Copy class="h-3 w-3 text-muted-foreground" />
                </button>
              </div>
            </td>
            <td class="py-2.5 px-3 align-middle w-20">
              <span
                :class="[
                  'inline-flex items-center rounded-full px-1.5 py-0.5 text-xs font-medium border',
                  getProviderClass(token.provider)
                ]"
              >
                {{ getProviderDisplayName(token.provider) }}
              </span>
            </td>
            <td class="py-2.5 px-3 align-middle w-20">
              <span
                :class="[
                  'inline-flex items-center rounded-full px-1.5 py-0.5 text-xs font-medium border',
                  getTypeClass(token.token_type)
                ]"
              >
                {{ getTypeDisplayName(token.token_type) }}
              </span>
            </td>
            <td class="py-2.5 px-3 align-middle w-20">
              <span
                :class="[
                  'inline-flex items-center rounded-full px-1.5 py-0.5 text-xs font-medium border',
                  getStatusClass(token.status)
                ]"
              >
                {{ token.status }}
              </span>
            </td>
            <td class="py-2.5 px-3 align-middle w-20 text-xs tabular-nums">
              {{ token.remaining_queries === -1 ? '-' : token.remaining_queries }}
            </td>
            <td class="py-2.5 px-3 align-middle w-20 text-xs tabular-nums">
              {{ token.heavy_remaining_queries === -1 ? '-' : token.heavy_remaining_queries }}
            </td>
            <td class="py-2.5 px-3 align-middle w-32">
              <div class="flex flex-wrap gap-1">
                <span
                  v-for="tag in token.tags"
                  :key="tag"
                  class="inline-flex items-center rounded px-1.5 py-0.5 text-xs bg-gray-100 text-gray-700"
                >
                  {{ tag }}
                </span>
                <span v-if="token.tags.length === 0" class="text-xs text-muted-foreground">-</span>
              </div>
            </td>
            <td class="py-2.5 px-3 align-middle w-40">
              <span 
                v-if="token.note" 
                class="text-xs text-gray-700" 
                :title="token.note"
              >
                {{ token.note.length > 20 ? token.note.substring(0, 20) + '...' : token.note }}
              </span>
              <span v-else class="text-xs text-muted-foreground">-</span>
            </td>
            <td class="py-2.5 px-3 align-middle w-32 text-xs text-muted-foreground">
              {{ formatTime(token.created_time) }}
            </td>
            <td class="py-2.5 px-3 align-middle text-right w-28">
              <div class="flex items-center justify-end gap-1">
                <button
                  @click="testToken(token)"
                  class="inline-flex items-center justify-center rounded-md text-xs font-medium transition-colors hover:bg-blue-50 hover:text-blue-700 h-7 w-7"
                  title="测试Token"
                >
                  <Play class="h-3.5 w-3.5" />
                </button>
                <button
                  @click="openEditModal(token)"
                  class="inline-flex items-center justify-center rounded-md text-xs font-medium transition-colors hover:bg-accent hover:text-accent-foreground h-7 w-7"
                  title="编辑信息"
                >
                  <Edit2 class="h-3.5 w-3.5" />
                </button>
                <button
                  @click="deleteToken(token)"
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
          <h3 class="text-lg font-semibold">编辑 Token 信息</h3>
          <button @click="closeEditModal" class="text-muted-foreground hover:text-foreground transition-colors">
            <X class="h-4 w-4" />
          </button>
        </div>
        <div class="p-5 space-y-4">
          <div class="space-y-2">
            <label class="text-sm font-medium text-muted-foreground">Token</label>
            <textarea
              v-model="editTokenValue"
              rows="3"
              class="flex w-full rounded-md border border-input bg-background px-3 py-2 text-xs font-mono ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-50 resize-none"
              placeholder="输入 Token 值"
            />
            <p class="text-xs text-muted-foreground">修改 Token 值会保留原有的标签和备注</p>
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
        </div>
        <div class="flex justify-end gap-2 p-5 border-t border-border">
          <UiButton variant="outline" @click="closeEditModal">取消</UiButton>
          <UiButton @click="saveEdit">保存</UiButton>
        </div>
      </div>
    </div>
  </Teleport>
</template>
