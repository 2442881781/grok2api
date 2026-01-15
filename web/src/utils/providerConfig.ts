/**
 * 供应商配置共享状态
 * 用于替代各处硬编码的供应商列表
 */

import { ref } from 'vue'
import { getProviderConfigs, type ProviderConfig } from '@/api/providers'
import type { ProviderName } from '@/types'

// 全局供应商配置缓存
const allProviders = ref<ProviderConfig[]>([])
const isLoaded = ref(false)
const isLoading = ref(false)

// 默认的硬编码列表（作为降级方案）
const DEFAULT_PROVIDERS: ProviderConfig[] = [
    { provider_key: 'grok', display_name: 'xAI (Grok)', status: 'active', sort_order: 1 },
    { provider_key: 'openai', display_name: 'OpenAI', status: 'active', sort_order: 2 },
    { provider_key: 'claude', display_name: 'Anthropic', status: 'active', sort_order: 3 },
    { provider_key: 'gemini', display_name: 'Google AI', status: 'active', sort_order: 4 },
    { provider_key: 'kiro', display_name: 'Kiro (AWS)', status: 'active', sort_order: 5 },
    { provider_key: 'vertex-gemini', display_name: 'Vertex AI', status: 'active', sort_order: 6 }
]

/**
 * 加载供应商配置
 */
export async function loadProviders(): Promise<ProviderConfig[]> {
    if (isLoaded.value) {
        return allProviders.value
    }

    if (isLoading.value) {
        // 等待正在进行的加载完成
        return new Promise((resolve) => {
            const checkLoaded = setInterval(() => {
                if (isLoaded.value) {
                    clearInterval(checkLoaded)
                    resolve(allProviders.value)
                }
            }, 50)
        })
    }

    isLoading.value = true
    try {
        const providers = await getProviderConfigs('active')
        if (providers && providers.length > 0) {
            allProviders.value = providers
        } else {
            allProviders.value = DEFAULT_PROVIDERS
        }
        isLoaded.value = true
    } catch (error) {
        console.warn('[ProviderConfig] Failed to load from API, using defaults:', error)
        allProviders.value = DEFAULT_PROVIDERS
        isLoaded.value = true
    } finally {
        isLoading.value = false
    }

    return allProviders.value
}

/**
 * 获取所有供应商配置（同步，需先调用 loadProviders）
 */
export function getProviders(): ProviderConfig[] {
    if (!isLoaded.value) {
        return DEFAULT_PROVIDERS
    }
    return allProviders.value
}

/**
 * 获取供应商显示名称
 */
export function getProviderLabel(providerKey: string): string {
    const provider = allProviders.value.find(p => p.provider_key === providerKey)
    if (provider) {
        return provider.display_name
    }
    // 从默认列表中查找
    const defaultProvider = DEFAULT_PROVIDERS.find(p => p.provider_key === providerKey)
    return defaultProvider?.display_name || providerKey
}

/**
 * 获取已启用的供应商键列表
 */
export function getActiveProviderKeys(): ProviderName[] {
    const providers = isLoaded.value ? allProviders.value : DEFAULT_PROVIDERS
    return providers
        .filter(p => p.status === 'active')
        .map(p => p.provider_key as ProviderName)
}

/**
 * 检查供应商是否支持
 */
export function isProviderSupported(providerKey: string): boolean {
    const providers = isLoaded.value ? allProviders.value : DEFAULT_PROVIDERS
    return providers.some(p => p.provider_key === providerKey && p.status === 'active')
}

/**
 * 刷新供应商配置（清除缓存并重新加载）
 */
export async function refreshProviders(): Promise<ProviderConfig[]> {
    isLoaded.value = false
    return loadProviders()
}

// 导出响应式状态供组件使用
export { allProviders, isLoaded }
