<script setup lang="ts">
/**
 * ModelConfigModal - 模型功能配置编辑弹窗
 * 
 * 根据模型支持的功能动态渲染配置表单
 */
import { ref, watch, computed } from 'vue'
import { X, Globe, Terminal, Brain, Image, Shield, Database, Loader2, Settings2 } from 'lucide-vue-next'
import UiButton from '@/components/ui/Button.vue'
import { toast } from '@/composables/useToast'
import * as modelsApi from '@/api/models'
import type { FeatureSchemaItem, ModelFeatureConfig } from '@/api/models'

const props = defineProps<{
  modelId: string
  modelName: string
}>()

const emit = defineEmits<{
  close: []
  saved: []
}>()

// 状态
const loading = ref(false)
const saving = ref(false)
const hasFeatures = ref(false)
const schema = ref<Record<string, FeatureSchemaItem>>({})
const config = ref<ModelFeatureConfig>({})
const supportedFeatures = ref<string[]>([])

// 图标映射
const iconMap: Record<string, any> = {
  globe: Globe,
  terminal: Terminal,
  brain: Brain,
  image: Image,
  shield: Shield,
  database: Database,
}

// 加载配置
async function loadConfig() {
  loading.value = true
  try {
    // 并行加载 schema 和当前配置
    const [schemaData, configData] = await Promise.all([
      modelsApi.getModelFeatureSchema(props.modelId),
      modelsApi.getModelFeatures(props.modelId)
    ])
    
    hasFeatures.value = schemaData.has_features
    schema.value = schemaData.schema
    supportedFeatures.value = schemaData.supported_features
    config.value = configData
    
  } catch (error) {
    console.error('加载配置失败:', error)
    toast.error('加载配置失败')
  } finally {
    loading.value = false
  }
}

// 保存配置
async function saveConfig() {
  saving.value = true
  try {
    const result = await modelsApi.updateModelFeatures(props.modelId, config.value)
    if (result.success) {
      toast.success('配置已保存')
      emit('saved')
      emit('close')
    } else {
      toast.error(result.message || '保存失败')
    }
  } catch (error) {
    console.error('保存配置失败:', error)
    toast.error('保存失败')
  } finally {
    saving.value = false
  }
}

// 重置为默认值
function resetToDefault() {
  const newConfig: ModelFeatureConfig = {}
  for (const [key, schemaItem] of Object.entries(schema.value)) {
    ;(newConfig as any)[key] = schemaItem.default
  }
  config.value = newConfig
  toast.info('已重置为默认配置')
}

// 监听 modelId 变化
watch(() => props.modelId, () => {
  if (props.modelId) {
    loadConfig()
  }
}, { immediate: true })

// 获取配置值
function getConfigValue(key: string): any {
  return (config.value as any)[key]
}

// 设置配置值
function setConfigValue(key: string, value: any) {
  ;(config.value as any)[key] = value
}
</script>

<template>
  <div class="fixed inset-0 z-50 flex items-center justify-center">
    <!-- 遮罩层 -->
    <div 
      class="absolute inset-0 bg-black/50 backdrop-blur-sm"
      @click="emit('close')"
    />
    
    <!-- 弹窗内容 -->
    <div class="relative bg-background border border-border rounded-xl shadow-2xl w-full max-w-lg mx-4 max-h-[90vh] overflow-hidden">
      <!-- 头部 -->
      <div class="flex items-center justify-between px-6 py-4 border-b border-border">
        <div class="flex items-center gap-3">
          <div class="p-2 rounded-lg bg-primary/10">
            <Settings2 class="w-5 h-5 text-primary" />
          </div>
          <div>
            <h3 class="font-semibold text-foreground">模型功能配置</h3>
            <p class="text-xs text-muted-foreground">{{ modelName }}</p>
          </div>
        </div>
        <button 
          @click="emit('close')"
          class="p-2 rounded-lg hover:bg-muted transition-colors"
        >
          <X class="w-5 h-5" />
        </button>
      </div>
      
      <!-- 内容区域 -->
      <div class="p-6 overflow-y-auto max-h-[60vh]">
        <!-- 加载中 -->
        <div v-if="loading" class="flex items-center justify-center py-12">
          <Loader2 class="w-8 h-8 animate-spin text-primary" />
        </div>
        
        <!-- 无可配置功能 -->
        <div v-else-if="!hasFeatures" class="text-center py-12">
          <div class="w-16 h-16 mx-auto mb-4 rounded-full bg-muted flex items-center justify-center">
            <Settings2 class="w-8 h-8 text-muted-foreground" />
          </div>
          <p class="text-muted-foreground">该模型暂无可配置的高级功能</p>
          <p class="text-xs text-muted-foreground mt-2">只有特定模型（如 Gemini 3）支持高级功能配置</p>
        </div>
        
        <!-- 配置表单 -->
        <div v-else class="space-y-6">
          <div 
            v-for="(schemaItem, key) in schema" 
            :key="key"
            class="flex items-start gap-4 p-4 rounded-lg border border-border hover:border-primary/30 transition-colors"
          >
            <!-- 图标 -->
            <div class="p-2 rounded-lg bg-primary/10 flex-shrink-0">
              <component 
                :is="iconMap[schemaItem.icon || 'settings'] || Settings2" 
                class="w-5 h-5 text-primary" 
              />
            </div>
            
            <!-- 内容 -->
            <div class="flex-1 min-w-0">
              <div class="flex items-center justify-between mb-1">
                <h4 class="font-medium text-foreground">{{ schemaItem.title }}</h4>
                
                <!-- Boolean 开关 -->
                <label v-if="schemaItem.type === 'boolean'" class="relative inline-flex items-center cursor-pointer">
                  <input 
                    type="checkbox" 
                    :checked="getConfigValue(key)"
                    @change="setConfigValue(key, ($event.target as HTMLInputElement).checked)"
                    class="sr-only peer"
                  />
                  <div class="w-11 h-6 bg-muted rounded-full peer peer-checked:bg-primary after:content-[''] after:absolute after:top-0.5 after:left-0.5 after:bg-white after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:after:translate-x-5"></div>
                </label>
              </div>
              
              <p class="text-sm text-muted-foreground mb-2">{{ schemaItem.description }}</p>
              
              <!-- Select 下拉框 -->
              <select 
                v-if="schemaItem.type === 'select'"
                :value="getConfigValue(key)"
                @change="setConfigValue(key, ($event.target as HTMLSelectElement).value)"
                class="w-full px-3 py-2 text-sm border border-border rounded-lg bg-background focus:outline-none focus:ring-2 focus:ring-primary/20"
              >
                <option 
                  v-for="option in schemaItem.options" 
                  :key="option.value" 
                  :value="option.value"
                >
                  {{ option.label }}
                </option>
              </select>
            </div>
          </div>
        </div>
      </div>
      
      <!-- 底部按钮 -->
      <div v-if="hasFeatures && !loading" class="flex items-center justify-between px-6 py-4 border-t border-border bg-muted/30">
        <button 
          @click="resetToDefault"
          class="text-sm text-muted-foreground hover:text-foreground transition-colors"
        >
          重置为默认
        </button>
        <div class="flex items-center gap-3">
          <UiButton variant="ghost" @click="emit('close')">
            取消
          </UiButton>
          <UiButton 
            variant="primary" 
            :loading="saving"
            @click="saveConfig"
          >
            保存配置
          </UiButton>
        </div>
      </div>
    </div>
  </div>
</template>
