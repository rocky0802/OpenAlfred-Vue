import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

const target = process.env.API_PROXY_TARGET || 'http://127.0.0.1:7788'
export default defineConfig({
  plugins: [vue()],
  server: { host: '0.0.0.0', proxy: { '/api': { target, changeOrigin: true }, '/static': { target, changeOrigin: true } } },
})
