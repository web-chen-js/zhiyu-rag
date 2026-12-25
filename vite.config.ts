import tailwindcss from '@tailwindcss/vite'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
export default defineConfig({
  // 只解析已使用的图标，减少低内存机器上构建所需的模块数。
  resolve: {alias: [{find: /^@lucide\/vue$/, replacement: fileURLToPath(new URL('./web/icons.js',import.meta.url))}]},
  plugins: [vue(),tailwindcss()],
  build: {rollupOptions:{output:{manualChunks(id){
    if (/node_modules\/(motion|motion-v|motion-dom|motion-utils|framer-motion)\//.test(id)) return 'motion'
    if (/node_modules\/(vue|@vue)\//.test(id)) return 'vue'
  }}}},
  server: {host:'127.0.0.1', port:5186,proxy:{'/api':'http://127.0.0.1:8766'}}
})
