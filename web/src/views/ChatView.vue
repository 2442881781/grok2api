<script setup lang="ts">
/**
 * ChatView - Chat 测试页面
 * Requirements: 5.1, 5.2, 5.3, 5.5
 * - 5.1: 显示聊天界面和消息输入
 * - 5.2: 调用 chat API 并显示流式响应
 * - 5.3: 支持模型选择
 * - 5.5: 支持清空对话
 */
import { ref, computed, onMounted, nextTick, watch, defineProps, withDefaults } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'

// Props
interface Props {
  embedded?: boolean
}

withDefaults(defineProps<Props>(), {
  embedded: false
})
import { storeToRefs } from 'pinia'
import { useChatStore } from '@/stores/chat'
import { useSettingsStore } from '@/stores/settings'
import { toast } from '@/composables/useToast'
import UiButton from '@/components/ui/Button.vue'
import UiSelect from '@/components/ui/Select.vue'
import { Send, Trash2, Bot, User, Loader2, Image, X } from 'lucide-vue-next'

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
const { messages, model, availableModels, loading, streamingContent, hasMessages } = storeToRefs(chatStore)

const inputMessage = ref('')
const messagesContainer = ref<HTMLElement | null>(null)
const streamEnabled = ref(true)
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

// 是否是视频模型
const isVideoModel = computed(() => model.value === 'grok-imagine-0.9')

// 默认 API Key（从 settings 获取）
const defaultApiKey = computed(() => settingsStore.grok?.api_key || '')

// 模型分组选项
const modelOptions = computed(() => {
  const textModels = availableModels.value.filter(m => m !== 'grok-imagine-0.9')
  const videoModels = availableModels.value.filter(m => m === 'grok-imagine-0.9')
  return [
    { label: '文本模型', options: textModels.map(m => ({ value: m, label: m === 'grok-4-heavy' ? 'grok-4-heavy (Super)' : m })) },
    { label: '图片/视频模型', options: videoModels.map(m => ({ value: m, label: 'grok-imagine-0.9 (视频生成)' })) }
  ]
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
  await chatStore.fetchModels()
  // 总是获取最新的设置，确保 API Key 是最新的
  await settingsStore.fetchSettings()
  // 设置默认 API Key
  if (settingsStore.grok?.api_key) {
    customApiKey.value = settingsStore.grok.api_key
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

// 发送消息
async function handleSend() {
  const content = inputMessage.value.trim()
  if (!content && uploadedImages.value.length === 0) return
  if (loading.value) return

  inputMessage.value = ''
  status.value = '发送中...'
  startTime.value = Date.now()
  
  try {
    // 使用自定义 API Key（如果有输入的话）
    const apiKey = customApiKey.value.trim() || undefined
    await chatStore.sendMessage(content, apiKey)
    
    const elapsed = Date.now() - (startTime.value || Date.now())
    duration.value = `${(elapsed / 1000).toFixed(2)}s`
    status.value = '完成'
    
    // 清空图片
    uploadedImages.value = []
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

// 清空对话
function handleClear() {
  chatStore.clearMessages()
  status.value = '就绪'
  duration.value = '-'
  tokenCount.value = '-'
  uploadedImages.value = []
  toast.success('对话已清空')
}

// 切换模型
function handleModelChange(newModel: string | number) {
  chatStore.setModel(String(newModel))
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
</script>

<template>
  <div class="grid gap-6 lg:grid-cols-4">
    <!-- 左侧配置区 -->
    <div class="lg:col-span-1 space-y-4">
      <!-- 请求配置 -->
      <div class="rounded-lg border border-border bg-background p-4">
        <h3 class="text-sm font-semibold mb-4">请求配置</h3>
        <div class="space-y-4">
          <div class="space-y-2">
            <label class="text-sm font-medium text-muted-foreground">模型</label>
            <select
              :value="model"
              class="flex h-9 w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
              @change="handleModelChange(($event.target as HTMLSelectElement).value)"
            >
              <optgroup v-for="group in modelOptions" :key="group.label" :label="group.label">
                <option v-for="opt in group.options" :key="opt.value" :value="opt.value">
                  {{ opt.label }}
                </option>
              </optgroup>
            </select>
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
</template>
