import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/health': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
  preview: {
    port: 4173,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
      '/health': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
  build: {
    // element-plus 为全量引入（单块约 950 kB，gzip 约 306 kB），放宽告警阈值避免误报
    chunkSizeWarningLimit: 1100,
    rollupOptions: {
      output: {
        // 依赖单独成块：发版只改业务代码时，element-plus / vue 运行时命中不可变缓存，不用整包重下
        manualChunks: {
          'element-plus': ['element-plus'],
          'vue-vendor': ['vue', 'vue-router', 'axios'],
        },
      },
    },
  },
})
