import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  server: {
    host: '127.0.0.1',
    port: 21001,
    proxy: {
      '/api': { target: 'http://127.0.0.1:21002', changeOrigin: true, ws: true },
      '/ws': { target: 'ws://127.0.0.1:21002', ws: true },
      '/external/matrix': {
        target: 'https://matrix.openharmony.cn',
        changeOrigin: true,
        rewrite: path => path.replace(/^\/external\/matrix/, '/api'),
      },
    },
  },
  plugins: [vue(), tailwindcss()],
})
