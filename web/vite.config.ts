import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url))
    }
  },
  build: {
    // 生产构建优化
    target: 'es2015',
    outDir: 'dist',
    assetsDir: 'assets',
    // 启用 CSS 代码分割
    cssCodeSplit: true,
    // 生成 sourcemap 用于调试（生产环境可设为 false）
    sourcemap: false,
    // 压缩选项 - 使用 esbuild（默认）
    minify: 'esbuild',
    // 代码分割配置
    rollupOptions: {
      output: {
        // 入口文件命名
        entryFileNames: 'assets/[name]-[hash].js',
        // chunk 文件命名
        chunkFileNames: 'assets/[name]-[hash].js',
        // 静态资源命名
        assetFileNames: 'assets/[name]-[hash].[ext]',
        // 手动分割代码块
        manualChunks: {
          // Vue 核心库
          'vue-vendor': ['vue', 'vue-router', 'pinia'],
          // UI 相关库
          'ui-vendor': ['lucide-vue-next'],
          // HTTP 客户端
          'axios-vendor': ['axios']
        }
      }
    },
    // chunk 大小警告阈值 (KB)
    chunkSizeWarningLimit: 500
  },
  // 预览服务器配置（用于本地预览生产构建）
  preview: {
    port: 4173,
    host: true
  }
})
