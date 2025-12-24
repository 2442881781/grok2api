<script setup lang="ts">
/**
 * ManageView - 管理控制台主页面
 * 使用 Tab 切换方式，与原始 HTML 保持一致
 */
import { ref } from 'vue'
import AppHeader from '@/components/layout/AppHeader.vue'
import TokensPanel from './TokensView.vue'
import SettingsPanel from './SettingsView.vue'
import ChatPanel from './ChatView.vue'

type TabType = 'tokens' | 'settings' | 'chat'

const activeTab = ref<TabType>('tokens')

const tabs = [
  { id: 'tokens' as TabType, name: 'Token 管理' },
  { id: 'settings' as TabType, name: 'Setting 配置' },
  { id: 'chat' as TabType, name: 'Chat 测试' }
]

function switchTab(tab: TabType) {
  activeTab.value = tab
}
</script>

<template>
  <div class="min-h-screen bg-background">
    <AppHeader />
    
    <main class="mx-auto max-w-7xl px-6 py-6">
      <!-- Tab 导航 -->
      <div class="border-b border-border mb-6">
        <nav class="flex space-x-8">
          <button
            v-for="tab in tabs"
            :key="tab.id"
            @click="switchTab(tab.id)"
            :class="[
              'border-b-2 text-sm font-medium py-3 px-1 transition-all',
              activeTab === tab.id
                ? 'border-primary text-foreground'
                : 'border-transparent text-muted-foreground hover:text-foreground hover:border-border'
            ]"
          >
            {{ tab.name }}
          </button>
        </nav>
      </div>

      <!-- Tab 内容 -->
      <div v-show="activeTab === 'tokens'">
        <TokensPanel :embedded="true" />
      </div>
      <div v-show="activeTab === 'settings'">
        <SettingsPanel :embedded="true" />
      </div>
      <div v-show="activeTab === 'chat'">
        <ChatPanel :embedded="true" />
      </div>
    </main>
  </div>
</template>
