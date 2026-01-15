<script setup lang="ts">
/**
 * DocsView - API 接入教程页面
 * 提供系统 API 接入指南和示例代码
 */
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import AppHeader from '@/components/layout/AppHeader.vue'
import { Copy, Check, Code, Terminal, BookOpen, Zap, Server, Key, Database, RefreshCcw, Trash2, ToggleLeft, Activity, List, Info } from 'lucide-vue-next'
import { toast } from '@/composables/useToast'

// 当前选中的代码语言
const activeLanguage = ref<'curl' | 'python' | 'javascript' | 'go'>('curl')

const route = useRoute()

// 复制状态
const copiedStates = ref<Record<string, boolean>>({})

onMounted(() => {
  // 处理进入页面时的 hash 滚动
  if (route.hash) {
    const id = route.hash.substring(1)
    setTimeout(() => {
      scrollToSection(id)
    }, 100)
  }
})

// 监听 hash 变化
watch(() => route.hash, (newHash) => {
  if (newHash) {
    const id = newHash.substring(1)
    scrollToSection(id)
  }
})

// 获取当前域名
const baseUrl = computed(() => {
  if (typeof window !== 'undefined') {
    return window.location.origin
  }
  return 'http://localhost:5000'
})

// Gemini 原生代码示例
const geminiExamples = computed(() => ({
  curl: `curl -X POST "${baseUrl.value}/gemini/v1beta/models/gemini-2.5-flash:streamGenerateContent" \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer YOUR_API_KEY" \\
  -d '{
    "contents": [
      {"role": "user", "parts": [{"text": "Hello!"}]}
    ]
  }'`,
  python: `from google import genai

client = genai.Client(
    api_key="YOUR_API_KEY",
    http_options={"api_version": "v1beta", "base_url": "${baseUrl.value}/gemini"}
)

response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents="Hello!"
)

print(response.text)`,
  javascript: `import { GoogleGenAI } from "@google/genai";

const ai = new GoogleGenAI({
  apiKey: "YOUR_API_KEY",
  httpOptions: { baseUrl: "${baseUrl.value}/gemini/v1beta" }
});

const response = await ai.models.generateContent({
  model: "gemini-2.5-flash",
  contents: "Hello!"
});

console.log(response.text);`,
  go: `package main

import (
    "context"
    "fmt"
    "google.golang.org/genai"
)

func main() {
    ctx := context.Background()
    client, _ := genai.NewClient(ctx, &genai.ClientConfig{
        APIKey:  "YOUR_API_KEY",
        Backend: genai.BackendGeminiAPI,
        // 设置自定义 Base URL
    })

    model := client.GenerativeModel("gemini-2.5-flash")
    resp, _ := model.GenerateContent(ctx, genai.Text("Hello!"))
    fmt.Println(resp.Text())
}`
}))

// OpenAI 兼容代码示例
const codeExamples = computed(() => ({
  curl: {
    chat: `curl -X POST "${baseUrl.value}/v1/chat/completions" \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer YOUR_API_KEY" \\
  -d '{
    "model": "claude/claude-sonnet-4-20250514",
    "messages": [
      {"role": "user", "content": "Hello!"}
    ],
    "stream": false
  }'`,
    chatStream: `curl -X POST "${baseUrl.value}/v1/chat/completions" \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer YOUR_API_KEY" \\
  -d '{
    "model": "gemini/gemini-2.5-flash",
    "messages": [
      {"role": "user", "content": "Write a short poem"}
    ],
    "stream": true
  }'`,
    models: `curl "${baseUrl.value}/v1/models" \\
  -H "Authorization: Bearer YOUR_API_KEY"`
  },
  python: {
    chat: `from openai import OpenAI

client = OpenAI(
    api_key="YOUR_API_KEY",
    base_url="${baseUrl.value}/v1"
)

response = client.chat.completions.create(
    model="claude/claude-sonnet-4-20250514",
    messages=[
        {"role": "user", "content": "Hello!"}
    ]
)

print(response.choices[0].message.content)`,
    chatStream: `from openai import OpenAI

client = OpenAI(
    api_key="YOUR_API_KEY",
    base_url="${baseUrl.value}/v1"
)

stream = client.chat.completions.create(
    model="gemini/gemini-2.5-flash",
    messages=[
        {"role": "user", "content": "Write a short poem"}
    ],
    stream=True
)

for chunk in stream:
    if chunk.choices[0].delta.content:
        print(chunk.choices[0].delta.content, end="")`,
    models: `from openai import OpenAI

client = OpenAI(
    api_key="YOUR_API_KEY",
    base_url="${baseUrl.value}/v1"
)

models = client.models.list()
for model in models.data:
    print(model.id)`
  },
  javascript: {
    chat: `import OpenAI from 'openai';

const client = new OpenAI({
  apiKey: 'YOUR_API_KEY',
  baseURL: '${baseUrl.value}/v1'
});

const response = await client.chat.completions.create({
  model: 'claude/claude-sonnet-4-20250514',
  messages: [
    { role: 'user', content: 'Hello!' }
  ]
});

console.log(response.choices[0].message.content);`,
    chatStream: `import OpenAI from 'openai';

const client = new OpenAI({
  apiKey: 'YOUR_API_KEY',
  baseURL: '${baseUrl.value}/v1'
});

const stream = await client.chat.completions.create({
  model: 'gemini/gemini-2.5-flash',
  messages: [
    { role: 'user', content: 'Write a short poem' }
  ],
  stream: true
});

for await (const chunk of stream) {
  process.stdout.write(chunk.choices[0]?.delta?.content || '');
}`,
    models: `import OpenAI from 'openai';

const client = new OpenAI({
  apiKey: 'YOUR_API_KEY',
  baseURL: '${baseUrl.value}/v1'
});

const models = await client.models.list();
models.data.forEach(model => {
  console.log(model.id);
});`
  },
  go: {
    chat: `package main

import (
    "context"
    "fmt"
    openai "github.com/sashabaranov/go-openai"
)

func main() {
    config := openai.DefaultConfig("YOUR_API_KEY")
    config.BaseURL = "${baseUrl.value}/v1"
    client := openai.NewClientWithConfig(config)

    resp, err := client.CreateChatCompletion(
        context.Background(),
        openai.ChatCompletionRequest{
            Model: "claude/claude-sonnet-4-20250514",
            Messages: []openai.ChatCompletionMessage{
                {Role: "user", Content: "Hello!"},
            },
        },
    )
    if err != nil {
        panic(err)
    }
    fmt.Println(resp.Choices[0].Message.Content)
}`,
    chatStream: `package main

import (
    "context"
    "fmt"
    "io"
    openai "github.com/sashabaranov/go-openai"
)

func main() {
    config := openai.DefaultConfig("YOUR_API_KEY")
    config.BaseURL = "${baseUrl.value}/v1"
    client := openai.NewClientWithConfig(config)

    stream, err := client.CreateChatCompletionStream(
        context.Background(),
        openai.ChatCompletionRequest{
            Model: "gemini/gemini-2.5-flash",
            Messages: []openai.ChatCompletionMessage{
                {Role: "user", Content: "Write a short poem"},
            },
            Stream: true,
        },
    )
    if err != nil {
        panic(err)
    }
    defer stream.Close()

    for {
        resp, err := stream.Recv()
        if err == io.EOF {
            break
        }
        if err != nil {
            panic(err)
        }
        fmt.Print(resp.Choices[0].Delta.Content)
    }
}`,
    models: `package main

import (
    "context"
    "fmt"
    openai "github.com/sashabaranov/go-openai"
)

func main() {
    config := openai.DefaultConfig("YOUR_API_KEY")
    config.BaseURL = "${baseUrl.value}/v1"
    client := openai.NewClientWithConfig(config)

    models, err := client.ListModels(context.Background())
    if err != nil {
        panic(err)
    }
    for _, model := range models.Models {
        fmt.Println(model.ID)
    }
}`
  }
}))

// 上下文查询示例代码 (移出模板以避免语法冲突)
const contextQueryExample = computed(() => {
  return `curl -X POST "${baseUrl.value}/api/admin/cache/content" \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer YOUR_API_KEY" \\
  -d '{
    "cache_name": "cachedContents/xxx",
    "api_key": "YOUR_VERTEX_AI_API_KEY"
  }'`
})

// Vertex 高级功能示例代码 (移出模板以避免语法冲突)
const vertexFuncCallRequestExample = computed(() => {
  return `{
  "contents": [
    {"role": "user", "parts": [{"text": "What is the weather in Boston?"}]}
  ],
  "tools": [{
    "functionDeclarations": [{
      "name": "get_current_weather",
      "description": "Get the current weather in a given location",
      "parameters": {
        "type": "object",
        "properties": {
          "location": {
            "type": "string",
            "description": "The city and state, e.g. San Francisco, CA"
          }
        },
        "required": ["location"]
      }
    }]
  }],
  "toolConfig": {
    "functionCallingConfig": {
      "mode": "AUTO"
    }
  }
}`
})

const vertexJsonSchemaRequestExample = computed(() => {
  return `{
  "contents": [
    {"role": "user", "parts": [{"text": "List 3 popular cookie recipes with name and prep time"}]}
  ],
  "generationConfig": {
    "responseMimeType": "application/json",
    "responseSchema": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "recipe_name": {"type": "string"},
          "prep_time_minutes": {"type": "integer"}
        },
        "required": ["recipe_name", "prep_time_minutes"]
      }
    }
  }
}`
})

const vertexCurlFuncCallExample = computed(() => {
  return `curl -X POST "${baseUrl.value}/vertex-gemini/v1beta/models/gemini-2.5-flash:generateContent" \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer YOUR_API_KEY" \\
  -d '{
    "contents": [{"role": "user", "parts": [{"text": "What is the weather in Boston?"}]}],
    "tools": [{"functionDeclarations": [{"name": "get_weather", "description": "Get weather", "parameters": {"type": "object", "properties": {"location": {"type": "string"}}, "required": ["location"]}}]}],
    "toolConfig": {"functionCallingConfig": {"mode": "AUTO"}}
  }'`
})

const vertexCurlJsonSchemaExample = computed(() => {
  return `curl -X POST "${baseUrl.value}/vertex-gemini/v1beta/models/gemini-2.5-flash:generateContent" \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer YOUR_API_KEY" \\
  -d '{
    "contents": [{"role": "user", "parts": [{"text": "Extract: John is 30 years old"}]}],
    "generationConfig": {
      "responseMimeType": "application/json",
      "responseSchema": {"type": "object", "properties": {"name": {"type": "string"}, "age": {"type": "integer"}}, "required": ["name", "age"]}
    }
  }'`
})

// 复制代码
async function copyCode(code: string, key: string) {
  try {
    await navigator.clipboard.writeText(code)
    copiedStates.value[key] = true
    toast.success('已复制到剪贴板')
    setTimeout(() => {
      copiedStates.value[key] = false
    }, 2000)
  } catch {
    toast.error('复制失败')
  }
}

// 语言标签配置
const languageTabs = [
  { key: 'curl', label: 'cURL', icon: Terminal },
  { key: 'python', label: 'Python', icon: Code },
  { key: 'javascript', label: 'JavaScript', icon: Code },
  { key: 'go', label: 'Go', icon: Code }
] as const

// 导航菜单配置
const sections = [
  { id: 'openai-format', label: 'OpenAI 兼容格式', icon: Zap },
  { id: 'gemini-native', label: 'Gemini 原生格式', icon: Zap },
  { id: 'vertex-native', label: 'Vertex Gemini 原生', icon: Zap },
  { id: 'openai-endpoints', label: 'OpenAI 兼容端点', icon: Server },
  { id: 'gemini-endpoints', label: 'Gemini 原生端点', icon: Server },
  { id: 'vertex-endpoints', label: 'Vertex Gemini 端点', icon: Server },
  { id: 'vertex-features', label: 'Vertex 高级功能', icon: Code, badge: 'NEW', badgeColor: 'orange' },
  { id: 'context-apis', label: '上下文查询接口', icon: Database, badge: 'NEW', badgeColor: 'indigo' },
  { id: 'model-naming', label: '模型命名规范', icon: BookOpen },
  { id: 'openai-examples', label: 'OpenAI 示例代码', icon: Code },
  { id: 'gemini-examples', label: 'Gemini 示例代码', icon: Code },
  { id: 'faq', label: '常见问题', icon: Info }
]

// 滚动到指定部分
function scrollToSection(id: string) {
  const element = document.getElementById(id)
  if (element) {
    const headerHeight = 80
    const elementPosition = element.getBoundingClientRect().top
    const offsetPosition = elementPosition + window.pageYOffset - headerHeight

    window.scrollTo({
      top: offsetPosition,
      behavior: 'smooth'
    })
  }
}
</script>

<template>
  <div class="min-h-screen bg-background">
    <AppHeader />

    <main class="mx-auto max-w-7xl px-6 py-8">
      <div class="flex flex-col lg:flex-row gap-8">
        <!-- 左侧导航栏 -->
        <aside class="hidden lg:block w-64 shrink-0">
          <nav class="sticky top-24 space-y-1">
            <p class="text-xs font-semibold text-muted-foreground px-3 mb-2 uppercase tracking-wider">
              目录
            </p>
             <button
               v-for="section in sections"
               :key="section.id"
               @click="scrollToSection(section.id)"
               class="w-full flex items-center gap-2.5 px-3 py-2 text-sm font-medium rounded-md transition-colors hover:bg-accent hover:text-accent-foreground text-left"
             >
               <component :is="section.icon" class="h-4 w-4 shrink-0" />
               <span class="flex-1">{{ section.label }}</span>
               <span 
                 v-if="section.badge" 
                 :class="[
                   'text-xs px-1.5 py-0.5 rounded font-semibold shrink-0',
                   section.badgeColor === 'orange' ? 'bg-orange-100 dark:bg-orange-900/30 text-orange-700 dark:text-orange-300' :
                   section.badgeColor === 'indigo' ? 'bg-indigo-100 dark:bg-indigo-900/30 text-indigo-700 dark:text-indigo-300' :
                   'bg-blue-100 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300'
                 ]"
               >
                 {{ section.badge }}
               </span>
             </button>
          </nav>
        </aside>

        <!-- 右侧内容区 -->
        <div class="flex-1 space-y-12 max-w-4xl">
        <!-- 页面标题 -->
        <div class="text-center space-y-2">
          <h1 class="text-3xl font-bold">API 接入教程</h1>
          <p class="text-muted-foreground">
            本系统提供三种 API 接入方式：OpenAI 兼容格式、Gemini 原生格式 和 Vertex Gemini 原生格式
          </p>
        </div>

        <!-- 快速开始 - OpenAI 兼容 -->
        <section id="openai-format" class="rounded-lg border border-border bg-card p-6 space-y-4 shadow-sm">
          <div class="flex items-center gap-2">
            <Zap class="h-5 w-5 text-yellow-500" />
            <h2 class="text-xl font-semibold">方式一：OpenAI 兼容格式</h2>
            <span class="text-xs bg-blue-100 dark:bg-blue-900 text-blue-800 dark:text-blue-200 px-2 py-0.5 rounded">推荐</span>
          </div>
          <p class="text-sm text-muted-foreground">适用于 IDE 插件、ChatGPT 客户端、OpenAI SDK 等</p>

          <div class="grid gap-4 md:grid-cols-3">
            <div class="rounded-lg border border-border p-4 space-y-2">
              <div class="flex items-center gap-2 text-primary">
                <Key class="h-4 w-4" />
                <span class="font-medium">1. 获取 API Key</span>
              </div>
              <p class="text-sm text-muted-foreground">
                在「秘钥管理」页面创建一个 API Key
              </p>
            </div>

            <div class="rounded-lg border border-border p-4 space-y-2">
              <div class="flex items-center gap-2 text-primary">
                <Server class="h-4 w-4" />
                <span class="font-medium">2. 设置 Base URL</span>
              </div>
              <p class="text-sm text-muted-foreground">
                <code class="text-xs bg-muted px-1 py-0.5 rounded">{{ baseUrl }}/v1</code>
              </p>
            </div>

            <div class="rounded-lg border border-border p-4 space-y-2">
              <div class="flex items-center gap-2 text-primary">
                <Code class="h-4 w-4" />
                <span class="font-medium">3. 开始调用</span>
              </div>
              <p class="text-sm text-muted-foreground">
                使用 OpenAI SDK 或 HTTP 客户端
              </p>
            </div>
          </div>

          <div class="rounded-lg bg-yellow-50 dark:bg-yellow-950/30 border border-yellow-200 dark:border-yellow-800 p-4">
            <p class="text-sm text-yellow-800 dark:text-yellow-200">
              <strong>注意：</strong>此端点不支持上下文缓存功能。如需使用上下文缓存，请使用 Vertex Gemini 原生端点。
            </p>
          </div>
        </section>

        <!-- 快速开始 - Gemini 原生 -->
        <section id="gemini-native" class="rounded-lg border border-border bg-card p-6 space-y-4 shadow-sm">
          <div class="flex items-center gap-2">
            <Zap class="h-5 w-5 text-green-500" />
            <h2 class="text-xl font-semibold">方式二：Gemini 原生格式</h2>
            <span class="text-xs bg-green-100 dark:bg-green-900 text-green-800 dark:text-green-200 px-2 py-0.5 rounded">无转换</span>
          </div>
          <p class="text-sm text-muted-foreground">适用于 Google GenAI SDK，支持嵌入、图片生成等 Gemini 特有功能</p>

          <div class="grid gap-4 md:grid-cols-3">
            <div class="rounded-lg border border-border p-4 space-y-2">
              <div class="flex items-center gap-2 text-primary">
                <Key class="h-4 w-4" />
                <span class="font-medium">1. 获取 API Key</span>
              </div>
              <p class="text-sm text-muted-foreground">
                在「秘钥管理」页面创建一个 API Key
              </p>
            </div>

            <div class="rounded-lg border border-border p-4 space-y-2">
              <div class="flex items-center gap-2 text-primary">
                <Server class="h-4 w-4" />
                <span class="font-medium">2. 设置 Base URL</span>
              </div>
              <p class="text-sm text-muted-foreground">
                <code class="text-xs bg-muted px-1 py-0.5 rounded">{{ baseUrl }}/gemini/v1beta</code>
              </p>
            </div>

            <div class="rounded-lg border border-border p-4 space-y-2">
              <div class="flex items-center gap-2 text-primary">
                <Code class="h-4 w-4" />
                <span class="font-medium">3. 开始调用</span>
              </div>
              <p class="text-sm text-muted-foreground">
                使用 Google GenAI SDK 或 HTTP
              </p>
            </div>
          </div>
          
          <div class="rounded-lg bg-yellow-50 dark:bg-yellow-950/30 border border-yellow-200 dark:border-yellow-800 p-4">
            <p class="text-sm text-yellow-800 dark:text-yellow-200">
              <strong>注意：</strong>此端点不支持上下文缓存功能。
            </p>
          </div>
        </section>

        <!-- 快速开始 - Vertex Gemini 原生 -->
        <section id="vertex-native" class="rounded-lg border border-border bg-card p-6 space-y-4 shadow-sm">
          <div class="flex items-center gap-2">
            <Zap class="h-5 w-5 text-purple-500" />
            <h2 class="text-xl font-semibold">方式三：Vertex Gemini 原生格式</h2>
            <span class="text-xs bg-purple-100 dark:bg-purple-900 text-purple-800 dark:text-purple-200 px-2 py-0.5 rounded">支持上下文缓存</span>
          </div>
          <p class="text-sm text-muted-foreground">专门用于 Vertex Gemini 的原生 API，支持上下文缓存功能，可减少重复上下文的 token 消耗</p>

          <div class="grid gap-4 md:grid-cols-3">
            <div class="rounded-lg border border-border p-4 space-y-2">
              <div class="flex items-center gap-2 text-primary">
                <Key class="h-4 w-4" />
                <span class="font-medium">1. 获取 API Key</span>
              </div>
              <p class="text-sm text-muted-foreground">
                在「秘钥管理」页面创建一个 API Key
              </p>
            </div>

            <div class="rounded-lg border border-border p-4 space-y-2">
              <div class="flex items-center gap-2 text-primary">
                <Server class="h-4 w-4" />
                <span class="font-medium">2. 设置 Base URL</span>
              </div>
              <p class="text-sm text-muted-foreground">
                <code class="text-xs bg-muted px-1 py-0.5 rounded">{{ baseUrl }}/vertex-gemini/v1beta</code>
              </p>
            </div>

            <div class="rounded-lg border border-border p-4 space-y-2">
              <div class="flex items-center gap-2 text-primary">
                <Code class="h-4 w-4" />
                <span class="font-medium">3. 开始调用</span>
              </div>
              <p class="text-sm text-muted-foreground">
                使用 Google GenAI SDK 或 HTTP，支持缓存参数
              </p>
            </div>
          </div>
          
          <div class="rounded-lg bg-purple-50 dark:bg-purple-950/30 border border-purple-200 dark:border-purple-800 p-4">
            <p class="text-sm text-purple-800 dark:text-purple-200">
              <strong>上下文缓存：</strong>在请求中添加 <code class="text-xs bg-purple-100 dark:bg-purple-900 px-1 py-0.5 rounded">cache_name</code> 参数指定缓存，或使用 <code class="text-xs bg-purple-100 dark:bg-purple-900 px-1 py-0.5 rounded">use_cache: true</code> 自动选择可用缓存。
            </p>
          </div>
        </section>

        <!-- API 端点 - OpenAI 兼容 -->
        <section id="openai-endpoints" class="rounded-lg border border-border bg-card p-6 space-y-4 shadow-sm">
          <div class="flex items-center gap-2">
            <Server class="h-5 w-5 text-blue-500" />
            <h2 class="text-xl font-semibold">OpenAI 兼容端点</h2>
          </div>

          <div class="overflow-x-auto">
            <table class="w-full text-sm">
              <thead>
                <tr class="border-b border-border">
                  <th class="text-left py-2 px-4 font-medium">端点</th>
                  <th class="text-left py-2 px-4 font-medium">方法</th>
                  <th class="text-left py-2 px-4 font-medium">说明</th>
                  <th class="text-left py-2 px-4 font-medium">上下文缓存</th>
                </tr>
              </thead>
              <tbody>
                <tr class="border-b border-border">
                  <td class="py-2 px-4"><code class="text-xs bg-muted px-1 py-0.5 rounded">/v1/chat/completions</code></td>
                  <td class="py-2 px-4"><span class="text-green-600 font-medium">POST</span></td>
                  <td class="py-2 px-4 text-muted-foreground">聊天补全（支持流式）</td>
                  <td class="py-2 px-4"><span class="text-gray-400">❌</span></td>
                </tr>
                <tr class="border-b border-border">
                  <td class="py-2 px-4"><code class="text-xs bg-muted px-1 py-0.5 rounded">/v1/models</code></td>
                  <td class="py-2 px-4"><span class="text-blue-600 font-medium">GET</span></td>
                  <td class="py-2 px-4 text-muted-foreground">获取可用模型列表</td>
                  <td class="py-2 px-4"><span class="text-gray-400">-</span></td>
                </tr>
              </tbody>
            </table>
          </div>

          <div class="rounded-lg bg-yellow-50 dark:bg-yellow-950/30 border border-yellow-200 dark:border-yellow-800 p-4">
            <p class="text-sm text-yellow-800 dark:text-yellow-200">
              <strong>注意：</strong>此端点不支持上下文缓存功能。如需使用上下文缓存，请使用 Vertex Gemini 原生端点。
            </p>
          </div>
        </section>

        <!-- API 端点 - Gemini 原生 -->
        <section id="gemini-endpoints" class="rounded-lg border border-border bg-card p-6 space-y-4 shadow-sm">
          <div class="flex items-center gap-2">
            <Server class="h-5 w-5 text-green-500" />
            <h2 class="text-xl font-semibold">Gemini 原生端点</h2>
          </div>

          <div class="overflow-x-auto">
            <table class="w-full text-sm">
              <thead>
                <tr class="border-b border-border">
                  <th class="text-left py-2 px-4 font-medium">端点</th>
                  <th class="text-left py-2 px-4 font-medium">方法</th>
                  <th class="text-left py-2 px-4 font-medium">说明</th>
                  <th class="text-left py-2 px-4 font-medium">上下文缓存</th>
                </tr>
              </thead>
              <tbody>
                <tr class="border-b border-border">
                  <td class="py-2 px-4"><code class="text-xs bg-muted px-1 py-0.5 rounded">/gemini/v1beta/models/{model}:generateContent</code></td>
                  <td class="py-2 px-4"><span class="text-green-600 font-medium">POST</span></td>
                  <td class="py-2 px-4 text-muted-foreground">文本生成（非流式）</td>
                  <td class="py-2 px-4"><span class="text-gray-400">❌</span></td>
                </tr>
                <tr class="border-b border-border">
                  <td class="py-2 px-4"><code class="text-xs bg-muted px-1 py-0.5 rounded">/gemini/v1beta/models/{model}:streamGenerateContent</code></td>
                  <td class="py-2 px-4"><span class="text-green-600 font-medium">POST</span></td>
                  <td class="py-2 px-4 text-muted-foreground">文本生成（流式）</td>
                  <td class="py-2 px-4"><span class="text-gray-400">❌</span></td>
                </tr>
                <tr class="border-b border-border">
                  <td class="py-2 px-4"><code class="text-xs bg-muted px-1 py-0.5 rounded">/gemini/v1beta/models/{model}:embedContent</code></td>
                  <td class="py-2 px-4"><span class="text-green-600 font-medium">POST</span></td>
                  <td class="py-2 px-4 text-muted-foreground">文本嵌入</td>
                  <td class="py-2 px-4"><span class="text-gray-400">❌</span></td>
                </tr>
              </tbody>
            </table>
          </div>

          <div class="rounded-lg bg-yellow-50 dark:bg-yellow-950/30 border border-yellow-200 dark:border-yellow-800 p-4">
            <p class="text-sm text-yellow-800 dark:text-yellow-200">
              <strong>注意：</strong>此端点不支持上下文缓存功能。如需使用上下文缓存，请使用 Vertex Gemini 原生端点。
            </p>
          </div>
          
          <div class="rounded-lg bg-green-50 dark:bg-green-950/30 border border-green-200 dark:border-green-800 p-4">
            <p class="text-sm text-green-800 dark:text-green-200">
              <strong>提示：</strong>Gemini 原生端点兼容 Google GenAI SDK，可直接修改 base_url 使用。
            </p>
          </div>
        </section>

        <!-- API 端点 - Vertex Gemini 原生 -->
        <section id="vertex-endpoints" class="rounded-lg border border-border bg-card p-6 space-y-4 shadow-sm">
          <div class="flex items-center gap-2">
            <Server class="h-5 w-5 text-purple-500" />
            <h2 class="text-xl font-semibold">Vertex Gemini 原生端点（支持上下文缓存）</h2>
          </div>

          <div class="overflow-x-auto">
            <table class="w-full text-sm">
              <thead>
                <tr class="border-b border-border">
                  <th class="text-left py-2 px-4 font-medium">端点</th>
                  <th class="text-left py-2 px-4 font-medium">方法</th>
                  <th class="text-left py-2 px-4 font-medium">说明</th>
                  <th class="text-left py-2 px-4 font-medium">上下文缓存</th>
                </tr>
              </thead>
              <tbody>
                <tr class="border-b border-border">
                  <td class="py-2 px-4"><code class="text-xs bg-muted px-1 py-0.5 rounded">/vertex-gemini/v1beta/models/{model}:generateContent</code></td>
                  <td class="py-2 px-4"><span class="text-green-600 font-medium">POST</span></td>
                  <td class="py-2 px-4 text-muted-foreground">文本生成（非流式）</td>
                  <td class="py-2 px-4"><span class="text-green-600 font-medium">✅</span></td>
                </tr>
                <tr class="border-b border-border">
                  <td class="py-2 px-4"><code class="text-xs bg-muted px-1 py-0.5 rounded">/vertex-gemini/v1beta/models/{model}:streamGenerateContent</code></td>
                  <td class="py-2 px-4"><span class="text-green-600 font-medium">POST</span></td>
                  <td class="py-2 px-4 text-muted-foreground">文本生成（流式）</td>
                  <td class="py-2 px-4"><span class="text-green-600 font-medium">✅</span></td>
                </tr>
                <tr class="border-b border-border">
                  <td class="py-2 px-4"><code class="text-xs bg-muted px-1 py-0.5 rounded">/vertex-gemini/v1beta/models/{model}:embedContent</code></td>
                  <td class="py-2 px-4"><span class="text-green-600 font-medium">POST</span></td>
                  <td class="py-2 px-4 text-muted-foreground">文本嵌入</td>
                  <td class="py-2 px-4"><span class="text-gray-400">❌</span></td>
                </tr>
              </tbody>
            </table>
          </div>

          <div class="rounded-lg bg-purple-50 dark:bg-purple-950/30 border border-purple-200 dark:border-purple-800 p-4 mt-4">
            <p class="text-sm text-purple-800 dark:text-purple-200">
              <strong>上下文缓存使用方法：</strong>在请求体中添加 <code class="text-xs bg-purple-100 dark:bg-purple-900 px-1 py-0.5 rounded">"cache_name": "your-cache-name"</code> 或 <code class="text-xs bg-purple-100 dark:bg-purple-900 px-1 py-0.5 rounded">"use_cache": true</code>。模型名直接使用，如 <code class="text-xs bg-purple-100 dark:bg-purple-900 px-1 py-0.5 rounded">gemini-2.5-flash</code>。
            </p>
          </div>

          <!-- Vertex Gemini 高级功能 -->
          <div id="vertex-features" class="space-y-6 pt-6 border-t border-border/50">
            <div class="flex items-center gap-2">
              <Code class="h-5 w-5 text-orange-500" />
              <h3 class="text-lg font-semibold">高级功能</h3>
              <span class="text-xs bg-orange-100 dark:bg-orange-900 text-orange-800 dark:text-orange-200 px-2 py-0.5 rounded">NEW</span>
            </div>

            <p class="text-sm text-muted-foreground">
              Vertex Gemini 原生端点支持以下高级功能：Function Calling (函数调用)、Structured Output (结构化输出/JSON Schema)。
            </p>

            <!-- Function Calling -->
            <div class="space-y-4">
              <h4 class="font-medium flex items-center gap-2">
                <span class="w-2 h-2 bg-blue-500 rounded-full"></span>
                Function Calling (函数调用)
              </h4>
              <p class="text-sm text-muted-foreground">
                让模型调用你定义的函数来获取外部数据或执行操作。模型会返回函数名称和参数，由你执行函数并返回结果。
              </p>

              <div class="space-y-2">
                <p class="text-xs font-medium text-muted-foreground uppercase tracking-wider">请求示例</p>
                <div class="relative">
                  <pre class="rounded-lg bg-muted p-4 overflow-x-auto text-xs"><code>{
  "contents": [
    {"role": "user", "parts": [{"text": "What is the weather in Boston?"}]}
  ],
  "tools": [{
    "functionDeclarations": [{
      "name": "get_current_weather",
      "description": "Get the current weather in a given location",
      "parameters": {
        "type": "object",
        "properties": {
          "location": {
            "type": "string",
            "description": "The city and state, e.g. San Francisco, CA"
          }
        },
        "required": ["location"]
      }
    }]
  }],
  "toolConfig": {
    "functionCallingConfig": {
      "mode": "AUTO"
    }
  }
}</code></pre>
                  <button
                    @click="copyCode(vertexFuncCallRequestExample, 'func-call-req')"
                    class="absolute top-2 right-2 p-2 rounded-md bg-background/80 hover:bg-background border border-border transition-colors"
                  >
                    <Check v-if="copiedStates['func-call-req']" class="h-4 w-4 text-green-500" />
                    <Copy v-else class="h-4 w-4 text-muted-foreground" />
                  </button>
                </div>
              </div>

              <div class="space-y-2">
                <p class="text-xs font-medium text-muted-foreground uppercase tracking-wider">响应示例 (模型返回函数调用)</p>
                <div class="relative">
                  <pre class="rounded-lg bg-muted p-4 overflow-x-auto text-xs"><code>{
  "candidates": [{
    "content": {
      "parts": [{
        "functionCall": {
          "name": "get_current_weather",
          "args": {"location": "Boston, MA"}
        }
      }],
      "role": "model"
    },
    "finishReason": "STOP"
  }]
}</code></pre>
                </div>
              </div>

              <div class="space-y-2">
                <p class="text-xs font-medium text-muted-foreground uppercase tracking-wider">提供函数结果后继续对话</p>
                <div class="relative">
                  <pre class="rounded-lg bg-muted p-4 overflow-x-auto text-xs"><code>{
  "contents": [
    {"role": "user", "parts": [{"text": "What is the weather in Boston?"}]},
    {"role": "model", "parts": [{"functionCall": {"name": "get_current_weather", "args": {"location": "Boston, MA"}}}]},
    {"role": "user", "parts": [{"functionResponse": {"name": "get_current_weather", "response": {"temperature": "38°F", "condition": "Cloudy"}}}]}
  ],
  "tools": [...]
}</code></pre>
                </div>
              </div>

              <div class="overflow-x-auto">
                <table class="w-full text-sm">
                  <thead>
                    <tr class="border-b border-border text-muted-foreground">
                      <th class="text-left py-2 px-4 font-medium text-xs uppercase">toolConfig.functionCallingConfig.mode</th>
                      <th class="text-left py-2 px-4 font-medium text-xs uppercase">说明</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr class="border-b border-border">
                      <td class="py-2 px-4"><code class="text-xs bg-muted px-1 py-0.5 rounded">AUTO</code></td>
                      <td class="py-2 px-4 text-muted-foreground">模型自动决定是否调用函数 (默认)</td>
                    </tr>
                    <tr class="border-b border-border">
                      <td class="py-2 px-4"><code class="text-xs bg-muted px-1 py-0.5 rounded">ANY</code></td>
                      <td class="py-2 px-4 text-muted-foreground">强制模型必须调用函数</td>
                    </tr>
                    <tr class="border-b border-border">
                      <td class="py-2 px-4"><code class="text-xs bg-muted px-1 py-0.5 rounded">NONE</code></td>
                      <td class="py-2 px-4 text-muted-foreground">禁用函数调用</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>

            <!-- Structured Output / JSON Schema -->
            <div class="space-y-4 pt-4 border-t border-border/50">
              <h4 class="font-medium flex items-center gap-2">
                <span class="w-2 h-2 bg-green-500 rounded-full"></span>
                Structured Output (结构化输出 / JSON Schema)
              </h4>
              <p class="text-sm text-muted-foreground">
                强制模型按照指定的 JSON Schema 格式输出，适用于需要解析响应的场景。
              </p>

              <div class="space-y-2">
                <p class="text-xs font-medium text-muted-foreground uppercase tracking-wider">请求示例</p>
                <div class="relative">
                  <pre class="rounded-lg bg-muted p-4 overflow-x-auto text-xs"><code>{
  "contents": [
    {"role": "user", "parts": [{"text": "List 3 popular cookie recipes with name and prep time"}]}
  ],
  "generationConfig": {
    "responseMimeType": "application/json",
    "responseSchema": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "recipe_name": {"type": "string"},
          "prep_time_minutes": {"type": "integer"}
        },
        "required": ["recipe_name", "prep_time_minutes"]
      }
    }
  }
}</code></pre>
                  <button
                    @click="copyCode(vertexJsonSchemaRequestExample, 'json-schema-req')"
                    class="absolute top-2 right-2 p-2 rounded-md bg-background/80 hover:bg-background border border-border transition-colors"
                  >
                    <Check v-if="copiedStates['json-schema-req']" class="h-4 w-4 text-green-500" />
                    <Copy v-else class="h-4 w-4 text-muted-foreground" />
                  </button>
                </div>
              </div>

              <div class="space-y-2">
                <p class="text-xs font-medium text-muted-foreground uppercase tracking-wider">响应示例</p>
                <div class="relative">
                  <pre class="rounded-lg bg-muted p-4 overflow-x-auto text-xs"><code>{
  "candidates": [{
    "content": {
      "parts": [{
        "text": "[{\"recipe_name\": \"Chocolate Chip Cookies\", \"prep_time_minutes\": 15}, {\"recipe_name\": \"Oatmeal Raisin Cookies\", \"prep_time_minutes\": 20}, {\"recipe_name\": \"Peanut Butter Cookies\", \"prep_time_minutes\": 12}]"
      }],
      "role": "model"
    },
    "finishReason": "STOP"
  }]
}</code></pre>
                </div>
              </div>

              <div class="rounded-lg bg-green-50 dark:bg-green-950/30 border border-green-200 dark:border-green-800 p-4">
                <p class="text-sm text-green-800 dark:text-green-200">
                  <strong>提示：</strong>如果只需要 JSON 格式但不需要特定 Schema，可以只设置 <code class="text-xs bg-green-100 dark:bg-green-900 px-1 py-0.5 rounded">"responseMimeType": "application/json"</code>，省略 <code class="text-xs bg-green-100 dark:bg-green-900 px-1 py-0.5 rounded">responseSchema</code>。
                </p>
              </div>
            </div>

            <!-- 完整 cURL 示例 -->
            <div class="space-y-4 pt-4 border-t border-border/50">
              <h4 class="font-medium flex items-center gap-2">
                <Terminal class="h-4 w-4" />
                完整 cURL 示例
              </h4>

              <div class="space-y-2">
                <p class="text-xs font-medium text-muted-foreground uppercase tracking-wider">Function Calling</p>
                <div class="relative">
                  <pre class="rounded-lg bg-muted p-4 overflow-x-auto text-xs"><code>curl -X POST "{{ baseUrl }}/vertex-gemini/v1beta/models/gemini-2.5-flash:generateContent" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -d '{
    "contents": [{"role": "user", "parts": [{"text": "What is the weather in Boston?"}]}],
    "tools": [{"functionDeclarations": [{"name": "get_weather", "description": "Get weather", "parameters": {"type": "object", "properties": {"location": {"type": "string"}}, "required": ["location"]}}]}],
    "toolConfig": {"functionCallingConfig": {"mode": "AUTO"}}
  }'</code></pre>
                  <button
                    @click="copyCode(vertexCurlFuncCallExample, 'curl-func-call')"
                    class="absolute top-2 right-2 p-2 rounded-md bg-background/80 hover:bg-background border border-border transition-colors"
                  >
                    <Check v-if="copiedStates['curl-func-call']" class="h-4 w-4 text-green-500" />
                    <Copy v-else class="h-4 w-4 text-muted-foreground" />
                  </button>
                </div>
              </div>

              <div class="space-y-2">
                <p class="text-xs font-medium text-muted-foreground uppercase tracking-wider">JSON Schema Output</p>
                <div class="relative">
                  <pre class="rounded-lg bg-muted p-4 overflow-x-auto text-xs"><code>curl -X POST "{{ baseUrl }}/vertex-gemini/v1beta/models/gemini-2.5-flash:generateContent" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -d '{
    "contents": [{"role": "user", "parts": [{"text": "Extract: John is 30 years old"}]}],
    "generationConfig": {
      "responseMimeType": "application/json",
      "responseSchema": {"type": "object", "properties": {"name": {"type": "string"}, "age": {"type": "integer"}}, "required": ["name", "age"]}
    }
  }'</code></pre>
                  <button
                    @click="copyCode(vertexCurlJsonSchemaExample, 'curl-json-schema')"
                    class="absolute top-2 right-2 p-2 rounded-md bg-background/80 hover:bg-background border border-border transition-colors"
                  >
                    <Check v-if="copiedStates['curl-json-schema']" class="h-4 w-4 text-green-500" />
                    <Copy v-else class="h-4 w-4 text-muted-foreground" />
                  </button>
                </div>
              </div>
            </div>

            <!-- 功能支持表格 -->
            <div class="space-y-4 pt-4 border-t border-border/50">
              <h4 class="font-medium">功能支持对比</h4>
              <div class="overflow-x-auto">
                <table class="w-full text-sm">
                  <thead>
                    <tr class="border-b border-border text-muted-foreground">
                      <th class="text-left py-2 px-4 font-medium text-xs uppercase">功能</th>
                      <th class="text-left py-2 px-4 font-medium text-xs uppercase">OpenAI 兼容</th>
                      <th class="text-left py-2 px-4 font-medium text-xs uppercase">Gemini 原生</th>
                      <th class="text-left py-2 px-4 font-medium text-xs uppercase">Vertex Gemini</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr class="border-b border-border">
                      <td class="py-2 px-4 font-medium">文本生成</td>
                      <td class="py-2 px-4"><span class="text-green-600">✅</span></td>
                      <td class="py-2 px-4"><span class="text-green-600">✅</span></td>
                      <td class="py-2 px-4"><span class="text-green-600">✅</span></td>
                    </tr>
                    <tr class="border-b border-border">
                      <td class="py-2 px-4 font-medium">流式响应</td>
                      <td class="py-2 px-4"><span class="text-green-600">✅</span></td>
                      <td class="py-2 px-4"><span class="text-green-600">✅</span></td>
                      <td class="py-2 px-4"><span class="text-green-600">✅</span></td>
                    </tr>
                    <tr class="border-b border-border">
                      <td class="py-2 px-4 font-medium">Function Calling</td>
                      <td class="py-2 px-4"><span class="text-green-600">✅</span></td>
                      <td class="py-2 px-4"><span class="text-gray-400">❌</span></td>
                      <td class="py-2 px-4"><span class="text-green-600">✅</span></td>
                    </tr>
                    <tr class="border-b border-border">
                      <td class="py-2 px-4 font-medium">JSON Schema 输出</td>
                      <td class="py-2 px-4"><span class="text-green-600">✅</span></td>
                      <td class="py-2 px-4"><span class="text-gray-400">❌</span></td>
                      <td class="py-2 px-4"><span class="text-green-600">✅</span></td>
                    </tr>
                    <tr class="border-b border-border">
                      <td class="py-2 px-4 font-medium">上下文缓存</td>
                      <td class="py-2 px-4"><span class="text-gray-400">❌</span></td>
                      <td class="py-2 px-4"><span class="text-gray-400">❌</span></td>
                      <td class="py-2 px-4"><span class="text-green-600">✅</span></td>
                    </tr>
                    <tr class="border-b border-border">
                      <td class="py-2 px-4 font-medium">图片生成</td>
                      <td class="py-2 px-4"><span class="text-gray-400">❌</span></td>
                      <td class="py-2 px-4"><span class="text-green-600">✅</span></td>
                      <td class="py-2 px-4"><span class="text-green-600">✅</span></td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <!-- 上下文管理与查询接口 (合并至此以增加可见性) -->
          <div id="context-apis" class="space-y-6 pt-6 border-t border-border/50">
            <div class="flex items-center gap-2">
              <Database class="h-5 w-5 text-indigo-500" />
              <h3 class="text-lg font-semibold">上下文管理与查询接口</h3>
            </div>

            <p class="text-sm text-muted-foreground">
              用于管理 Gemini 的上下文缓存 (Context Caching)，支持创建、查询内容、统计、同步及管理。
            </p>

            <!-- 基础管理接口 -->
            <div class="space-y-4">
              <h4 class="font-medium flex items-center gap-2 text-sm text-muted-foreground uppercase tracking-wider">
                <Activity class="h-4 w-4" /> 基础管理
              </h4>
              <div class="overflow-x-auto">
                <table class="w-full text-sm">
                  <thead>
                    <tr class="border-b border-border text-muted-foreground">
                      <th class="text-left py-2 px-4 font-medium uppercase text-xs">端点</th>
                      <th class="text-left py-2 px-4 font-medium uppercase text-xs">方法</th>
                      <th class="text-left py-2 px-4 font-medium uppercase text-xs">说明</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr class="border-b border-border hover:bg-muted/50 transition-colors">
                      <td class="py-3 px-4"><code class="text-xs bg-muted px-1.5 py-0.5 rounded">/api/admin/cache/stats</code></td>
                      <td class="py-3 px-4"><span class="text-blue-600 bg-blue-100 dark:bg-blue-900/30 px-2 py-0.5 rounded text-xs font-medium">GET</span></td>
                      <td class="py-3 px-4 text-muted-foreground">获取全局缓存统计信息</td>
                    </tr>
                    <tr class="border-b border-border hover:bg-muted/50 transition-colors">
                      <td class="py-3 px-4"><code class="text-xs bg-muted px-1.5 py-0.5 rounded">/api/admin/cache/list</code></td>
                      <td class="py-3 px-4"><span class="text-blue-600 bg-blue-100 dark:bg-blue-900/30 px-2 py-0.5 rounded text-xs font-medium">GET</span></td>
                      <td class="py-3 px-4 text-muted-foreground">获取缓存列表 (支持 model 筛选)</td>
                    </tr>
                    <tr class="border-b border-border hover:bg-muted/50 transition-colors">
                      <td class="py-3 px-4"><code class="text-xs bg-muted px-1.5 py-0.5 rounded">/api/admin/cache/sync</code></td>
                      <td class="py-3 px-4"><span class="text-green-600 bg-green-100 dark:bg-green-900/30 px-2 py-0.5 rounded text-xs font-medium">POST</span></td>
                      <td class="py-3 px-4 text-muted-foreground">实时同步缓存列表</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>

            <!-- 查询与操作接口 -->
            <div class="space-y-4 pt-4 border-t border-border/50">
              <h4 class="font-medium flex items-center gap-2 text-sm text-muted-foreground uppercase tracking-wider">
                <RefreshCcw class="h-4 w-4" /> 缓存查询与操作
              </h4>
              <div class="overflow-x-auto">
                <table class="w-full text-sm">
                  <thead>
                    <tr class="border-b border-border text-muted-foreground">
                      <th class="text-left py-2 px-4 font-medium uppercase text-xs">端点</th>
                      <th class="text-left py-2 px-4 font-medium uppercase text-xs">方法</th>
                      <th class="text-left py-2 px-4 font-medium uppercase text-xs">说明</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr class="border-b border-border hover:bg-muted/50 transition-colors">
                      <td class="py-3 px-4"><code class="text-xs bg-muted px-1.5 py-0.5 rounded">/api/admin/cache/{cache_name}</code></td>
                      <td class="py-3 px-4"><span class="text-blue-600 bg-blue-100 dark:bg-blue-900/30 px-2 py-0.5 rounded text-xs font-medium">GET</span></td>
                      <td class="py-3 px-4 text-muted-foreground">查询缓存元数据</td>
                    </tr>
                    <tr class="border-b border-border hover:bg-muted/50 transition-colors">
                      <td class="py-3 px-4"><code class="text-xs bg-muted px-1.5 py-0.5 rounded">/api/admin/cache/content</code></td>
                      <td class="py-3 px-4"><span class="text-green-600 bg-green-100 dark:bg-green-900/30 px-2 py-0.5 rounded text-xs font-medium">POST</span></td>
                      <td class="py-3 px-4 text-muted-foreground"><strong>查询缓存完整内容 (明文消息)</strong></td>
                    </tr>
                    <tr class="border-b border-border hover:bg-muted/50 transition-colors">
                      <td class="py-3 px-4"><code class="text-xs bg-muted px-1.5 py-0.5 rounded">/api/admin/cache/toggle</code></td>
                      <td class="py-3 px-4"><span class="text-green-600 bg-green-100 dark:bg-green-900/30 px-2 py-0.5 rounded text-xs font-medium">POST</span></td>
                      <td class="py-3 px-4 text-muted-foreground">开启/关闭自动路由</td>
                    </tr>
                    <tr class="border-b border-border hover:bg-muted/50 transition-colors">
                      <td class="py-3 px-4"><code class="text-xs bg-muted px-1.5 py-0.5 rounded">/api/admin/cache/delete</code></td>
                      <td class="py-3 px-4"><span class="text-red-600 bg-red-100 dark:bg-red-900/30 px-2 py-0.5 rounded text-xs font-medium">POST</span></td>
                      <td class="py-3 px-4 text-muted-foreground">删除缓存</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>

            <!-- 查询示例 -->
            <div class="space-y-4 pt-4">
              <h4 class="font-medium text-sm">查询示例</h4>
              
              <!-- 获取缓存内容示例 -->
              <div class="space-y-2">
                <p class="text-sm text-muted-foreground">查询特定缓存的完整文本内容 (POST 方式):</p>
                <div class="relative">
                  <pre class="rounded-lg bg-muted p-4 overflow-x-auto text-sm"><code>{{ contextQueryExample }}</code></pre>
                  <button
                    @click="copyCode(contextQueryExample, 'cache-content-demo')"
                    class="absolute top-2 right-2 p-2 rounded-md bg-background/80 hover:bg-background border border-border transition-colors"
                  >
                    <Check v-if="copiedStates['cache-content-demo']" class="h-4 w-4 text-green-500" />
                    <Copy v-else class="h-4 w-4 text-muted-foreground" />
                  </button>
                </div>
              </div>
            </div>

            <div class="rounded-lg bg-indigo-50 dark:bg-indigo-950/30 border border-indigo-200 dark:border-indigo-800 p-4">
              <p class="text-sm text-indigo-800 dark:text-indigo-200">
                <strong>提示：</strong>出于安全考虑，查询缓存内容需要额外提供原厂 API Key，以确保是由凭证的所有者发起的请求。
              </p>
            </div>
          </div>
        </section>


        <!-- 模型命名规范 -->
        <section id="model-naming" class="rounded-lg border border-border bg-card p-6 space-y-4 shadow-sm">
          <div class="flex items-center gap-2">
            <BookOpen class="h-5 w-5 text-purple-500" />
            <h2 class="text-xl font-semibold">模型命名规范</h2>
          </div>

          <p class="text-muted-foreground">
            模型名称使用 <code class="text-xs bg-muted px-1 py-0.5 rounded">provider/model</code> 格式，例如：
          </p>

          <div class="overflow-x-auto">
            <table class="w-full text-sm">
              <thead>
                <tr class="border-b border-border">
                  <th class="text-left py-2 px-4 font-medium">供应商</th>
                  <th class="text-left py-2 px-4 font-medium">示例模型</th>
                </tr>
              </thead>
              <tbody>
                <tr class="border-b border-border">
                  <td class="py-2 px-4 font-medium">Anthropic (Claude)</td>
                  <td class="py-2 px-4">
                    <code class="text-xs bg-muted px-1 py-0.5 rounded mr-1">claude/claude-sonnet-4-20250514</code>
                    <code class="text-xs bg-muted px-1 py-0.5 rounded">claude/claude-3-5-haiku-20241022</code>
                  </td>
                </tr>
                <tr class="border-b border-border">
                  <td class="py-2 px-4 font-medium">Google AI (Gemini)</td>
                  <td class="py-2 px-4">
                    <code class="text-xs bg-muted px-1 py-0.5 rounded mr-1">gemini/gemini-2.5-flash</code>
                    <code class="text-xs bg-muted px-1 py-0.5 rounded">gemini/gemini-2.5-pro</code>
                  </td>
                </tr>
                <tr class="border-b border-border">
                  <td class="py-2 px-4 font-medium">Vertex AI (Gemini)</td>
                  <td class="py-2 px-4">
                    <code class="text-xs bg-muted px-1 py-0.5 rounded mr-1">vertex-gemini/gemini-2.5-flash</code>
                    <code class="text-xs bg-muted px-1 py-0.5 rounded">vertex-gemini/gemini-2.5-pro</code>
                  </td>
                </tr>
                <tr class="border-b border-border">
                  <td class="py-2 px-4 font-medium">xAI (Grok)</td>
                  <td class="py-2 px-4">
                    <code class="text-xs bg-muted px-1 py-0.5 rounded mr-1">grok/grok-3</code>
                    <code class="text-xs bg-muted px-1 py-0.5 rounded">grok/grok-3-mini</code>
                  </td>
                </tr>
                <tr class="border-b border-border">
                  <td class="py-2 px-4 font-medium">OpenAI</td>
                  <td class="py-2 px-4">
                    <code class="text-xs bg-muted px-1 py-0.5 rounded mr-1">openai/gpt-4o</code>
                    <code class="text-xs bg-muted px-1 py-0.5 rounded">openai/gpt-4o-mini</code>
                  </td>
                </tr>
                <tr class="border-b border-border">
                  <td class="py-2 px-4 font-medium">Kiro (AWS)</td>
                  <td class="py-2 px-4">
                    <code class="text-xs bg-muted px-1 py-0.5 rounded mr-1">kiro/claude-sonnet-4-20250514</code>
                    <code class="text-xs bg-muted px-1 py-0.5 rounded">kiro/claude-3-5-haiku-20241022</code>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <div class="rounded-lg bg-blue-50 dark:bg-blue-950/30 border border-blue-200 dark:border-blue-800 p-4">
            <p class="text-sm text-blue-800 dark:text-blue-200">
              <strong>提示：</strong>可通过「模型管理」页面查看所有可用模型，或调用 <code class="text-xs bg-blue-100 dark:bg-blue-900 px-1 py-0.5 rounded">/v1/models</code> 接口获取。
            </p>
          </div>
        </section>

        <!-- 代码示例 - OpenAI 兼容 -->
        <section id="openai-examples" class="rounded-lg border border-border bg-card p-6 space-y-4 shadow-sm">
          <div class="flex items-center gap-2">
            <Code class="h-5 w-5 text-blue-500" />
            <h2 class="text-xl font-semibold">OpenAI 兼容格式示例</h2>
          </div>

          <!-- 语言切换 -->
          <div class="flex gap-1 border-b border-border">
            <button
              v-for="lang in languageTabs"
              :key="lang.key"
              @click="activeLanguage = lang.key"
              :class="[
                'flex items-center gap-1.5 px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors',
                activeLanguage === lang.key
                  ? 'border-primary text-primary'
                  : 'border-transparent text-muted-foreground hover:text-foreground'
              ]"
            >
              <component :is="lang.icon" class="h-4 w-4" />
              {{ lang.label }}
            </button>
          </div>

          <!-- 聊天补全示例 -->
          <div class="space-y-2">
            <h3 class="font-medium">聊天补全（非流式）</h3>
            <div class="relative">
              <pre class="rounded-lg bg-muted p-4 overflow-x-auto text-sm"><code>{{ codeExamples[activeLanguage].chat }}</code></pre>
              <button
                @click="copyCode(codeExamples[activeLanguage].chat, 'chat')"
                class="absolute top-2 right-2 p-2 rounded-md bg-background/80 hover:bg-background border border-border transition-colors"
              >
                <Check v-if="copiedStates['chat']" class="h-4 w-4 text-green-500" />
                <Copy v-else class="h-4 w-4 text-muted-foreground" />
              </button>
            </div>
          </div>

          <!-- 流式聊天示例 -->
          <div class="space-y-2">
            <h3 class="font-medium">聊天补全（流式）</h3>
            <div class="relative">
              <pre class="rounded-lg bg-muted p-4 overflow-x-auto text-sm"><code>{{ codeExamples[activeLanguage].chatStream }}</code></pre>
              <button
                @click="copyCode(codeExamples[activeLanguage].chatStream, 'chatStream')"
                class="absolute top-2 right-2 p-2 rounded-md bg-background/80 hover:bg-background border border-border transition-colors"
              >
                <Check v-if="copiedStates['chatStream']" class="h-4 w-4 text-green-500" />
                <Copy v-else class="h-4 w-4 text-muted-foreground" />
              </button>
            </div>
          </div>

          <!-- 获取模型列表示例 -->
          <div class="space-y-2">
            <h3 class="font-medium">获取模型列表</h3>
            <div class="relative">
              <pre class="rounded-lg bg-muted p-4 overflow-x-auto text-sm"><code>{{ codeExamples[activeLanguage].models }}</code></pre>
              <button
                @click="copyCode(codeExamples[activeLanguage].models, 'models')"
                class="absolute top-2 right-2 p-2 rounded-md bg-background/80 hover:bg-background border border-border transition-colors"
              >
                <Check v-if="copiedStates['models']" class="h-4 w-4 text-green-500" />
                <Copy v-else class="h-4 w-4 text-muted-foreground" />
              </button>
            </div>
          </div>
        </section>

        <!-- 代码示例 - Gemini 原生 -->
        <section id="gemini-examples" class="rounded-lg border border-border bg-card p-6 space-y-4 shadow-sm">
          <div class="flex items-center gap-2">
            <Code class="h-5 w-5 text-green-500" />
            <h2 class="text-xl font-semibold">Gemini 原生格式示例</h2>
          </div>

          <!-- 语言切换 -->
          <div class="flex gap-1 border-b border-border">
            <button
              v-for="lang in languageTabs"
              :key="'gemini-' + lang.key"
              @click="activeLanguage = lang.key"
              :class="[
                'flex items-center gap-1.5 px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors',
                activeLanguage === lang.key
                  ? 'border-green-500 text-green-600'
                  : 'border-transparent text-muted-foreground hover:text-foreground'
              ]"
            >
              <component :is="lang.icon" class="h-4 w-4" />
              {{ lang.label }}
            </button>
          </div>

          <!-- Gemini 示例 -->
          <div class="space-y-2">
            <h3 class="font-medium">文本生成</h3>
            <div class="relative">
              <pre class="rounded-lg bg-muted p-4 overflow-x-auto text-sm"><code>{{ geminiExamples[activeLanguage] }}</code></pre>
              <button
                @click="copyCode(geminiExamples[activeLanguage], 'gemini')"
                class="absolute top-2 right-2 p-2 rounded-md bg-background/80 hover:bg-background border border-border transition-colors"
              >
                <Check v-if="copiedStates['gemini']" class="h-4 w-4 text-green-500" />
                <Copy v-else class="h-4 w-4 text-muted-foreground" />
              </button>
            </div>
          </div>

          <div class="rounded-lg bg-green-50 dark:bg-green-950/30 border border-green-200 dark:border-green-800 p-4">
            <p class="text-sm text-green-800 dark:text-green-200">
              <strong>说明：</strong>Gemini 原生格式使用 <code class="text-xs bg-green-100 dark:bg-green-900 px-1 py-0.5 rounded">contents</code> 数组（role/parts），
              而非 OpenAI 的 <code class="text-xs bg-green-100 dark:bg-green-900 px-1 py-0.5 rounded">messages</code> 数组（role/content）。
            </p>
          </div>
        </section>

        <!-- 常见问题 -->
        <section id="faq" class="rounded-lg border border-border bg-card p-6 space-y-4 shadow-sm">
          <h2 class="text-xl font-semibold">常见问题</h2>

          <div class="space-y-4">
            <div class="space-y-2">
              <h3 class="font-medium">Q: 如何获取 API Key？</h3>
              <p class="text-sm text-muted-foreground">
                在「秘钥管理」页面创建新的 API Key。创建后请妥善保存，密钥只会显示一次。
              </p>
            </div>

            <div class="space-y-2">
              <h3 class="font-medium">Q: 支持哪些模型？</h3>
              <p class="text-sm text-muted-foreground">
                支持 Claude、Gemini、Grok、OpenAI 等多家供应商的模型。具体可用模型取决于「凭证管理」中配置的凭证。
              </p>
            </div>

            <div class="space-y-2">
              <h3 class="font-medium">Q: 请求返回 401 错误？</h3>
              <p class="text-sm text-muted-foreground">
                请检查 API Key 是否正确，以及是否已在请求头中设置 <code class="text-xs bg-muted px-1 py-0.5 rounded">Authorization: Bearer YOUR_API_KEY</code>。
              </p>
            </div>

            <div class="space-y-2">
              <h3 class="font-medium">Q: 如何使用指定的凭证？</h3>
              <p class="text-sm text-muted-foreground">
                可通过请求头 <code class="text-xs bg-muted px-1 py-0.5 rounded">X-Credential: 凭证值</code> 指定使用特定凭证，不传则自动从凭证池选择。
              </p>
            </div>

            <div class="space-y-2">
              <h3 class="font-medium">Q: 什么时候应该使用上下文缓存？</h3>
              <p class="text-sm text-muted-foreground">
                上下文缓存适用于需要重复发送相同上下文（如系统指令、历史对话）的场景，可显著减少 token 消耗。目前仅 <strong>Vertex Gemini 原生端点</strong>支持此功能。
              </p>
            </div>

            <div class="space-y-2">
              <h3 class="font-medium">Q: 如何选择合适的 API 端点？</h3>
              <p class="text-sm text-muted-foreground">
                • <strong>OpenAI 兼容端点</strong>：兼容性好，但不支持上下文缓存<br>
                • <strong>Gemini 原生端点</strong>：功能完整，无转换损耗，但不支持上下文缓存<br>
                • <strong>Vertex Gemini 原生端点</strong>：支持上下文缓存，推荐用于生产环境
              </p>
            </div>
          </div>
        </section>
        </div>
      </div>
    </main>
  </div>
</template>
