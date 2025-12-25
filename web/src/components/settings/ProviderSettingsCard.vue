<script setup lang="ts">
/**
 * ProviderSettingsCard - Provider 配置卡片组件
 * 基于 config_schema 动态渲染配置表单
 * Requirements: 9.1, 9.2, 9.5
 */
import { ref, computed, watch } from 'vue'
import UiButton from '@/components/ui/Button.vue'
import UiInput from '@/components/ui/Input.vue'
import type { ProviderConfigDetail, SchemaProperty } from '@/types'
import { Save, Power, PowerOff, ChevronDown, ChevronUp } from 'lucide-vue-next'

interface Props {
  provider: ProviderConfigDetail
  saving?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  saving: false
})

const emit = defineEmits<{
  save: [name: string, config: Record<string, unknown>]
  toggle: [name: string, enabled: boolean]
}>()

// Local form state
const formData = ref<Record<string, unknown>>({})
const expanded = ref(true)

// Initialize form data from provider config
function initFormData() {
  const data: Record<string, unknown> = {}
  const schema = props.provider.config_schema
  const currentConfig = props.provider.current_config
  
  for (const [key, prop] of Object.entries(schema.properties)) {
    if (key === 'enabled') continue // Skip enabled, handled by toggle
    
    // Use current config value or default
    if (currentConfig[key] !== undefined) {
      data[key] = currentConfig[key]
    } else if (prop.default !== undefined) {
      data[key] = prop.default
    } else {
      // Set type-appropriate default
      switch (prop.type) {
        case 'boolean':
          data[key] = false
          break
        case 'integer':
        case 'number':
          data[key] = 0
          break
        default:
          data[key] = ''
      }
    }
  }
  
  formData.value = data
}

// Watch for provider changes
watch(() => props.provider, () => {
  initFormData()
}, { immediate: true })

// Get sorted fields (excluding 'enabled')
const sortedFields = computed(() => {
  const schema = props.provider.config_schema
  return Object.entries(schema.properties)
    .filter(([key]) => key !== 'enabled')
    .map(([key, prop]) => ({
      key,
      prop: prop as SchemaProperty,
      required: schema.required?.includes(key) ?? false
    }))
})

// Provider icon based on name
const providerIcon = computed(() => {
  const icons: Record<string, string> = {
    grok: '🤖',
    openai: '🧠',
    claude: '🎭',
    gemini: '💎'
  }
  return icons[props.provider.name] || '⚙️'
})

// Status badge class
const statusClass = computed(() => {
  return props.provider.enabled
    ? 'bg-green-100 text-green-700 dark:bg-green-900/30 dark:text-green-400'
    : 'bg-gray-100 text-gray-500 dark:bg-gray-800 dark:text-gray-400'
})

// Handle save
function handleSave() {
  emit('save', props.provider.name, { ...formData.value })
}

// Handle toggle
function handleToggle() {
  emit('toggle', props.provider.name, !props.provider.enabled)
}

// Toggle expand/collapse
function toggleExpand() {
  expanded.value = !expanded.value
}
</script>

<template>
  <div class="rounded-lg border border-border bg-background overflow-hidden">
    <!-- Header with toggle -->
    <div 
      class="flex items-center justify-between p-4 border-b border-border cursor-pointer hover:bg-muted/50 transition-colors"
      @click="toggleExpand"
    >
      <div class="flex items-center gap-3">
        <span class="text-xl">{{ providerIcon }}</span>
        <h3 class="font-semibold">{{ provider.display_name }}</h3>
        <span 
          :class="[
            'px-2 py-0.5 text-xs rounded-full font-medium',
            statusClass
          ]"
        >
          {{ provider.enabled ? '已启用' : '已禁用' }}
        </span>
        <span v-if="provider.models_count > 0" class="text-xs text-muted-foreground">
          {{ provider.models_count }} 个模型
        </span>
      </div>
      <div class="flex items-center gap-2">
        <!-- Toggle button -->
        <UiButton 
          :variant="provider.enabled ? 'secondary' : 'outline'"
          size="sm"
          @click.stop="handleToggle"
          :title="provider.enabled ? '禁用' : '启用'"
        >
          <Power v-if="provider.enabled" class="h-4 w-4 text-green-600" />
          <PowerOff v-else class="h-4 w-4 text-gray-400" />
        </UiButton>
        <!-- Save button -->
        <UiButton 
          variant="secondary" 
          size="sm"
          :loading="saving" 
          @click.stop="handleSave"
          class="hover:bg-primary hover:text-primary-foreground"
        >
          <Save class="h-4 w-4 mr-1" />
          保存
        </UiButton>
        <!-- Expand/Collapse -->
        <component 
          :is="expanded ? ChevronUp : ChevronDown" 
          class="h-5 w-5 text-muted-foreground"
        />
      </div>
    </div>
    
    <!-- Dynamic form based on config_schema -->
    <div v-show="expanded" class="p-4">
      <div class="grid gap-4 lg:grid-cols-2 xl:grid-cols-3">
        <template v-for="field in sortedFields" :key="field.key">
          <div>
            <label class="text-sm font-medium text-muted-foreground mb-2 block">
              {{ field.prop.title }}
              <span v-if="field.required" class="text-red-500">*</span>
            </label>
            
            <!-- String input -->
            <UiInput 
              v-if="field.prop.type === 'string'"
              v-model="formData[field.key]"
              :type="field.prop.format === 'password' ? 'password' : 'text'"
              :placeholder="String(field.prop.default || '')"
            />
            
            <!-- Number input -->
            <UiInput 
              v-else-if="field.prop.type === 'integer' || field.prop.type === 'number'"
              v-model.number="formData[field.key]"
              type="number"
              :placeholder="String(field.prop.default || '')"
            />
            
            <!-- Boolean toggle -->
            <div v-else-if="field.prop.type === 'boolean'" class="flex items-center">
              <label class="relative inline-flex items-center cursor-pointer">
                <input 
                  type="checkbox" 
                  v-model="formData[field.key]" 
                  class="sr-only peer" 
                />
                <div class="w-11 h-6 bg-gray-200 peer-focus:outline-none peer-focus:ring-2 peer-focus:ring-ring rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-primary dark:bg-gray-700"></div>
                <span class="ml-2 text-sm text-muted-foreground">
                  {{ formData[field.key] ? '开启' : '关闭' }}
                </span>
              </label>
            </div>
          </div>
        </template>
      </div>
      
      <!-- Models list (if available) -->
      <div v-if="provider.models_count > 0" class="mt-4 pt-4 border-t border-border">
        <h4 class="text-sm font-medium text-muted-foreground mb-2">支持的模型</h4>
        <div class="flex flex-wrap gap-2">
          <span 
            v-for="model in provider.models" 
            :key="model.id"
            class="inline-flex items-center gap-1 px-2 py-1 text-xs rounded-md bg-muted"
          >
            {{ model.name }}
            <span v-if="model.is_default" class="text-primary">(默认)</span>
          </span>
        </div>
      </div>
    </div>
  </div>
</template>
