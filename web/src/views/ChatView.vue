<script setup lang="ts">
/**
 * ChatView - Chat 测试页面
 * Requirements: 5.1, 5.2, 5.3, 5.5, 10.7
 * - 5.1: 显示聊天界面和消息输入
 * - 5.2: 调用 chat API 并显示流式响应
 * - 5.3: 支持模型选择
 * - 5.5: 支持清空对话
 * - 10.7: 处理 Provider 禁用时的模型切换
 * - 支持选择凭证，根据凭证过滤可用模型
 */
import { ref, computed, onMounted, nextTick, watch } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'
import { storeToRefs } from 'pinia'
import { useChatStore } from '@/stores/chat'
import { useSettingsStore } from '@/stores/settings'
import { toast } from '@/composables/useToast'
import AppHeader from '@/components/layout/AppHeader.vue'
import UiButton from '@/components/ui/Button.vue'
import ModelSelector from '@/components/chat/ModelSelector.vue'
import { Send, Trash2, Bot, User, Loader2, Image, X, AlertCircle, Key } from 'lucide-vue-next'
import type { ModelInfo } from '@/types'
import { getSimpleCredentials, type SimpleCredential } from '@/api/credentials'

// 配置 marked
marked.setOptions({
  breaks: true,
  gfm: true
})

// Markdown 渲染函数
function renderMarkdown(content: string): string {
  const html = marked.parse(content) as string
  return DOMPurify.sanitize(html)
}

const chatStore = useChatStore()
const settingsStore = useSettingsStore()
const { 
  messages, 
  model, 
  availableModels, 
  loading, 
  streamingContent, 
  hasMessages,
  currentModel,
  modelsLoading,
  modelsError
} = storeToRefs(chatStore)

const inputMessage = ref('')
const messagesContainer = ref<HTMLElement | null>(null)
const streamEnabled = ref(true)
const apiFormat = ref<'openai' | 'gemini'>('openai') // API 格式
const autoExecuteTools = ref(false) // 自动执行工具
const customApiKey = ref('')

// 状态信息
const status = ref('就绪')
const duration = ref('-')
const tokenCount = ref('-')
const startTime = ref<number | null>(null)

// 图片上传
const uploadedImages = ref<Array<{ name: string; base64: string; type: string }>>([])
const fileInput = ref<HTMLInputElement | null>(null)
const isDragging = ref(false)

// 凭证选择
const credentials = ref<SimpleCredential[]>([])
const selectedCredential = ref<string>('')  // 选中的凭证值
const credentialsLoading = ref(false)

// 是否是视频模型
const isVideoModel = computed(() => {
  return currentModel.value?.capabilities?.includes('video_generation') || 
         model.value.includes('imagine')
})

// 是否是图片生成模型
const isImageModel = computed(() => {
  return currentModel.value?.capabilities?.includes('image_generation')
})

// 默认 API Key（从 settings 获取）
const defaultApiKey = computed(() => settingsStore.grok?.api_key || '')

// 当前选中的凭证信息
const currentCredential = computed(() => {
  if (!selectedCredential.value) return null
  return credentials.value.find(c => c.credential === selectedCredential.value) || null
})

// 根据选中凭证过滤模型列表
const filteredModels = computed(() => {
  if (!currentCredential.value) {
    // 未选择凭证，返回所有模型
    return availableModels.value
  }
  
  // 根据凭证的 provider 过滤模型
  const provider = currentCredential.value.provider
  return availableModels.value.filter(m => m.provider === provider)
})

// 转换模型列表为 ModelSelector 需要的格式
const modelSelectorItems = computed(() => {
  return filteredModels.value.map(m => ({
    id: m.id,
    name: m.name,
    provider: m.provider,
    provider_display: m.provider_display,
    capabilities: m.capabilities as any[],
    max_tokens: m.max_tokens,
    is_default: m.is_default
  }))
})

// 计算当前显示的消息（包括流式内容）
const displayMessages = computed(() => {
  const msgs = [...messages.value]
  if (loading.value && streamingContent.value) {
    msgs.push({
      role: 'assistant' as const,
      content: streamingContent.value,
      timestamp: Date.now()
    })
  }
  return msgs
})

// 初始化
onMounted(async () => {
  // 先获取设置，确保 API Key 可用
  await settingsStore.fetchSettings()
  // 设置默认 API Key
  const apiKey = settingsStore.grok?.api_key || ''
  if (apiKey) {
    customApiKey.value = apiKey
  }
  // 获取模型列表
  await chatStore.fetchModels(apiKey)
  // 获取凭证列表
  await fetchCredentials()
})

// 获取凭证列表
async function fetchCredentials() {
  credentialsLoading.value = true
  try {
    credentials.value = await getSimpleCredentials()
  } catch (error) {
    console.error('Failed to fetch credentials:', error)
  } finally {
    credentialsLoading.value = false
  }
}

// 监听凭证变化，自动调整模型选择
watch(selectedCredential, (newValue) => {
  if (newValue) {
    const cred = credentials.value.find(c => c.credential === newValue)
    if (cred) {
      // Vertex 凭证必须使用 OpenAI 格式
      if (cred.provider === 'vertex-gemini' && apiFormat.value !== 'openai') {
        apiFormat.value = 'openai'
        toast.info('Vertex 凭证已自动切换为 OpenAI 兼容格式')
      }

      // 检查当前模型是否属于该凭证的 provider
      const currentModelProvider = currentModel.value?.provider
      if (currentModelProvider !== cred.provider) {
        // 当前模型不属于该 provider，自动选择该 provider 的默认模型
        const providerModels = availableModels.value.filter(m => m.provider === cred.provider)
        if (providerModels.length > 0) {
          const defaultModel = providerModels.find(m => m.is_default) || providerModels[0]
          chatStore.setModel(defaultModel.id)
          toast.info(`已切换到 ${defaultModel.name}`)
        }
      }
    }
  }
})

// 滚动到底部
function scrollToBottom() {
  nextTick(() => {
    if (messagesContainer.value) {
      messagesContainer.value.scrollTop = messagesContainer.value.scrollHeight
    }
  })
}

// 监听消息变化，自动滚动
watch([messages, streamingContent], () => {
  scrollToBottom()
})

// 处理模型变更
function handleModelChange(newModel: ModelInfo | undefined) {
  if (newModel) {
    chatStore.setModel(newModel.id)
  }
}

// 处理模型不可用
function handleModelUnavailable() {
  const fallbackModel = chatStore.handleModelUnavailable()
  if (fallbackModel) {
    toast.warning(`当前模型不可用，已切换到 ${fallbackModel.name}`)
  } else {
    toast.error('没有可用的模型')
  }
}

// 发送消息
async function handleSend() {
  const content = inputMessage.value.trim()
  if (!content && uploadedImages.value.length === 0) return
  if (loading.value) return

  // 检查模型是否可用
  if (!currentModel.value && availableModels.value.length > 0) {
    handleModelUnavailable()
  }

  inputMessage.value = ''
  status.value = '发送中...'
  startTime.value = Date.now()
  
  // 准备图片数据
  const images = uploadedImages.value.length > 0 
    ? uploadedImages.value.map(img => ({ base64: img.base64, type: img.type }))
    : undefined
  
  // 清空图片（发送前清空，避免重复发送）
  const imagesToSend = images
  uploadedImages.value = []
  
  try {
    // API Key 用于认证，凭证用于指定使用哪个凭证调用服务
    const apiKey = customApiKey.value.trim() || undefined
    const credential = selectedCredential.value || undefined
    await chatStore.sendMessage(content, apiKey, credential, imagesToSend, apiFormat.value, autoExecuteTools.value)
    
    const elapsed = Date.now() - (startTime.value || Date.now())
    duration.value = `${(elapsed / 1000).toFixed(2)}s`
    status.value = '完成'
  } catch (error) {
    status.value = '失败'
    toast.error('发送消息失败，请重试')
    console.error('Send message error:', error)
  }
}

// 处理键盘事件
function handleKeydown(event: KeyboardEvent) {
  // 如果正在进行输入法组合输入（如中文输入），不触发发送
  if (event.isComposing) return
  
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    handleSend()
  }
}

// 清空对话（同时清除本地缓存）
function handleClear() {
  localStorage.removeItem('chat-store')
  chatStore.clearMessages()
  status.value = '就绪'
  duration.value = '-'
  tokenCount.value = '-'
  uploadedImages.value = []
  toast.success('对话已清空')
}

// 图片上传处理
function handleImageSelect(event: Event) {
  const target = event.target as HTMLInputElement
  if (target.files) {
    processImages(Array.from(target.files))
  }
}

function handleDrop(event: DragEvent) {
  event.preventDefault()
  isDragging.value = false
  if (event.dataTransfer?.files) {
    processImages(Array.from(event.dataTransfer.files))
  }
}

async function processImages(files: File[]) {
  const maxImages = isVideoModel.value ? 1 : 10
  
  for (const file of files) {
    if (!file.type.startsWith('image/')) {
      toast.error('请上传图片文件')
      continue
    }
    if (uploadedImages.value.length >= maxImages) {
      toast.warning(`最多上传 ${maxImages} 张图片`)
      break
    }
    
    const base64 = await fileToBase64(file)
    uploadedImages.value.push({
      name: file.name,
      base64,
      type: file.type
    })
  }
}

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result as string)
    reader.onerror = reject
    reader.readAsDataURL(file)
  })
}

function removeImage(index: number) {
  uploadedImages.value.splice(index, 1)
}

function clearImages() {
  uploadedImages.value = []
  if (fileInput.value) {
    fileInput.value.value = ''
  }
}

// 格式化时间
function formatTime(timestamp: number): string {
  return new Date(timestamp).toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit'
  })
}

// 重新加载模型列表
async function reloadModels() {
  const apiKey = customApiKey.value || settingsStore.grok?.api_key || ''
  await chatStore.fetchModels(apiKey)
  if (!modelsError.value) {
    toast.success('模型列表已刷新')
  }
}

// 处理凭证选择变化
function handleCredentialChange(event: Event) {
  const target = event.target as HTMLSelectElement
  selectedCredential.value = target.value
}

// 清除凭证选择
function clearCredentialSelection() {
  selectedCredential.value = ''
}
</script>

<template>
  <div class="min-h-screen bg-background">
    <AppHeader />
    
    <main class="mx-auto max-w-7xl px-6 py-6">
      <div class="grid gap-6 lg:grid-cols-4">
    <!-- 左侧配置区 -->
    <div class="lg:col-span-1 space-y-4">
      <!-- 请求配置 -->
      <div class="rounded-lg border border-border bg-background p-4">
        <h3 class="text-sm font-semibold mb-4">请求配置</h3>
        <div class="space-y-4">
          <!-- 凭证选择器 -->
          <div class="space-y-2">
            <div class="flex items-center justify-between">
              <label class="text-sm font-medium text-muted-foreground flex items-center gap-1">
                <Key class="h-3 w-3" />
                凭证
              </label>
              <button
                v-if="selectedCredential"
                class="text-xs text-muted-foreground hover:text-foreground"
                @click="clearCredentialSelection"
              >
                清除
              </button>
            </div>
            
            <!-- 加载状态 -->
            <div v-if="credentialsLoading" class="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 class="h-4 w-4 animate-spin" />
              加载凭证...
            </div>
            
            <!-- 凭证选择器 -->
            <select
              v-else
              :value="selectedCredential"
              @change="handleCredentialChange"
              class="flex h-9 w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
              :disabled="loading"
            >
              <option value="">不指定凭证 (自动负载均衡)</option>
              <optgroup 
                v-for="provider in [...new Set(credentials.map(c => c.provider))]" 
                :key="provider"
                :label="provider.toUpperCase()"
              >
                <option 
                  v-for="cred in credentials.filter(c => c.provider === provider)" 
                  :key="cred.credential"
                  :value="cred.credential"
                >
                  {{ cred.account || cred.credential_masked }} ({{ cred.credential_type }})
                </option>
              </optgroup>
            </select>
            
            <!-- 当前凭证信息 -->
            <div v-if="currentCredential" class="text-xs text-muted-foreground">
              <span class="text-primary">{{ currentCredential.provider.toUpperCase() }}</span>
              <span> · {{ currentCredential.credential_type }}</span>
              <span> · {{ currentCredential.status }}</span>
            </div>
          </div>

          <!-- 模型选择器 -->
          <div class="space-y-2">
            <div class="flex items-center justify-between">
              <label class="text-sm font-medium text-muted-foreground">模型</label>
              <button
                v-if="modelsError"
                class="text-xs text-primary hover:underline"
                @click="reloadModels"
              >
                重试
              </button>
            </div>
            
            <!-- 加载状态 -->
            <div v-if="modelsLoading" class="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 class="h-4 w-4 animate-spin" />
              加载模型列表...
            </div>
            
            <!-- 错误状态 -->
            <div v-else-if="modelsError" class="flex items-center gap-2 text-sm text-destructive">
              <AlertCircle class="h-4 w-4" />
              {{ modelsError }}
            </div>
            
            <!-- 模型选择器 -->
            <ModelSelector
              v-else
              v-model="model"
              :models="modelSelectorItems"
              :disabled="loading"
              @change="handleModelChange"
            />
            
            <!-- 当前模型信息 -->
            <div v-if="currentModel" class="text-xs text-muted-foreground">
              <span>{{ currentModel.provider_display }}</span>
              <span v-if="currentModel.max_tokens"> · 最大 {{ currentModel.max_tokens }} tokens</span>
            </div>
            <!-- 凭证过滤提示 -->
            <div v-if="currentCredential && filteredModels.length < availableModels.length" class="text-xs text-amber-500">
              已根据凭证过滤，显示 {{ filteredModels.length }}/{{ availableModels.length }} 个模型
            </div>
          </div>
          
          <div class="space-y-2">
            <label class="text-sm font-medium text-muted-foreground">流式输出</label>
            <select
              v-model="streamEnabled"
              class="flex h-9 w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
            >
              <option :value="true">是</option>
              <option :value="false">否</option>
            </select>
          </div>

          <!-- API 格式选择 -->
          <div class="space-y-2">
            <label class="text-sm font-medium text-muted-foreground">API 格式</label>
            <select
              v-model="apiFormat"
              class="flex h-9 w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
            >
              <option value="openai">OpenAI 兼容 (默认)</option>
              <option value="gemini">Gemini 原生 (Google SDK)</option>
            </select>
          </div>

          <!-- 自动执行工具 (仅 Gemini) -->
          <div v-if="apiFormat === 'gemini'" class="space-y-2">
            <label class="flex items-center space-x-2 cursor-pointer">
              <input 
                type="checkbox" 
                v-model="autoExecuteTools"
                class="rounded border-input text-primary focus:ring-primary h-4 w-4"
              />
              <span class="text-sm font-medium text-muted-foreground">自动执行插件 (绘图等)</span>
            </label>
            <p class="text-xs text-muted-foreground">开启后模型可调用 Imagen 进行绘画</p>
          </div>

          <div class="space-y-2">
            <label class="text-sm font-medium text-muted-foreground">API Key (可选)</label>
            <input
              v-model="customApiKey"
              type="password"
              autocomplete="off"
              data-form-type="other"
              :placeholder="defaultApiKey ? '已配置默认 API Key' : '留空使用默认配置'"
              class="flex h-9 w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
            />
          </div>
        </div>
      </div>

      <!-- 状态信息 -->
      <div class="rounded-lg border border-border bg-background p-4">
        <h3 class="text-sm font-semibold mb-2">状态信息</h3>
        <div class="text-xs space-y-1 text-muted-foreground">
          <div>状态: <span class="text-foreground">{{ status }}</span></div>
          <div>耗时: <span class="text-foreground">{{ duration }}</span></div>
          <div>Tokens: <span class="text-foreground">{{ tokenCount }}</span></div>
        </div>
      </div>

      <!-- 图片上传区域 -->
      <div class="rounded-lg border border-border bg-background p-4">
        <h3 class="text-sm font-semibold mb-3">图片上传</h3>
        <div class="space-y-3">
          <div
            class="border-2 border-dashed rounded-lg p-4 text-center cursor-pointer transition-colors"
            :class="isDragging ? 'border-primary bg-muted' : 'border-input hover:border-primary'"
            @click="fileInput?.click()"
            @dragover.prevent="isDragging = true"
            @dragleave="isDragging = false"
            @drop="handleDrop"
          >
            <input
              ref="fileInput"
              type="file"
              accept="image/*"
              class="hidden"
              multiple
              @change="handleImageSelect"
            />
            <Image class="mx-auto h-8 w-8 text-muted-foreground mb-2" />
            <p class="text-xs text-muted-foreground">点击或拖拽上传图片</p>
            <p class="text-xs text-muted-foreground mt-1">支持多张图片 / 视频模型仅限1张</p>
          </div>
          
          <!-- 图片预览 -->
          <div v-if="uploadedImages.length > 0">
            <div class="flex items-center justify-between mb-2">
              <span class="text-xs text-muted-foreground">已选择 {{ uploadedImages.length }} 张图片</span>
              <button @click="clearImages" class="text-xs text-red-500 hover:text-red-600">清除全部</button>
            </div>
            <div class="grid grid-cols-3 gap-2">
              <div v-for="(img, index) in uploadedImages" :key="index" class="relative group">
                <img :src="img.base64" :alt="img.name" class="w-full h-16 object-cover rounded" />
                <button
                  @click="removeImage(index)"
                  class="absolute -top-1 -right-1 bg-red-500 text-white rounded-full p-0.5 opacity-0 group-hover:opacity-100 transition-opacity"
                >
                  <X class="h-3 w-3" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- 视频模型提示 -->
      <div v-if="isVideoModel" class="rounded-lg border border-border bg-muted/50 p-3 text-xs text-muted-foreground">
        <div class="font-medium mb-1">💡 视频生成提示</div>
        <div>1. 上传1张图片作为起始帧</div>
        <div>2. 输入提示词描述动作</div>
        <div>3. 生成需要较长时间</div>
      </div>
    </div>

    <!-- 右侧聊天区 -->
    <div class="lg:col-span-3">
      <div class="rounded-lg border border-border bg-background flex flex-col" style="height: 600px;">
        <!-- 消息区域 -->
        <div
          ref="messagesContainer"
          class="flex-1 overflow-y-auto p-4 space-y-4"
        >
          <!-- Empty State -->
          <div
            v-if="!hasMessages && !loading"
            class="text-center text-muted-foreground text-sm py-8"
          >
            发送消息开始测试 API
          </div>

          <!-- Messages -->
          <div
            v-for="(message, index) in displayMessages"
            :key="index"
            class="flex gap-3"
            :class="message.role === 'user' ? 'flex-row-reverse' : ''"
          >
            <div
              class="flex-shrink-0 w-8 h-8 rounded-full flex items-center justify-center"
              :class="message.role === 'user' ? 'bg-primary text-primary-foreground' : 'bg-muted'"
            >
              <User v-if="message.role === 'user'" class="h-4 w-4" />
              <Bot v-else class="h-4 w-4" />
            </div>
            <div
              class="max-w-[70%] rounded-lg px-4 py-2"
              :class="message.role === 'user' ? 'bg-primary text-primary-foreground' : 'bg-muted'"
            >
              <div 
                v-if="message.role === 'assistant'" 
                class="prose prose-sm dark:prose-invert max-w-none break-words"
                v-html="renderMarkdown(message.content)"
              />
              <div v-else class="whitespace-pre-wrap break-words">{{ message.content }}</div>
              <div class="text-xs mt-1 opacity-70" :class="message.role === 'user' ? 'text-right' : ''">
                {{ formatTime(message.timestamp) }}
              </div>
            </div>
          </div>

          <!-- Loading -->
          <div v-if="loading && !streamingContent" class="flex gap-3">
            <div class="flex-shrink-0 w-8 h-8 rounded-full bg-muted flex items-center justify-center">
              <Bot class="h-4 w-4" />
            </div>
            <div class="bg-muted rounded-lg px-4 py-2 flex items-center gap-2">
              <Loader2 class="h-4 w-4 animate-spin" />
              <span class="text-muted-foreground">正在思考...</span>
            </div>
          </div>
        </div>

        <!-- 输入区域 -->
        <div class="border-t border-border p-4">
          <div class="flex gap-3">
            <textarea
              v-model="inputMessage"
              rows="2"
              placeholder="输入消息..."
              class="flex-1 rounded-md border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-ring resize-none"
              :disabled="loading"
              @keydown="handleKeydown"
            />
            <div class="flex flex-col gap-2">
              <UiButton
                :disabled="(!inputMessage.trim() && uploadedImages.length === 0) || loading"
                :loading="loading"
                @click="handleSend"
              >
                发送
              </UiButton>
              <UiButton
                variant="outline"
                :disabled="!hasMessages"
                @click="handleClear"
              >
                清空
              </UiButton>
            </div>
          </div>
        </div>
      </div>
    </div>
      </div>
    </main>
  </div>
</template>
