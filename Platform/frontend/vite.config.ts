import { defineConfig } from 'vite'
import { readFileSync } from 'node:fs'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'

const pyproject = readFileSync(
  new URL('../../pyproject.toml', import.meta.url),
  'utf8',
)
const projectSection = pyproject.match(/\[project\]([\s\S]*?)(?:\n\[|$)/)?.[1]
const appVersion = projectSection?.match(
  /^\s*version\s*=\s*["']([^"']+)["']/m,
)?.[1]

if (!appVersion) {
  throw new Error('pyproject.toml 缺少 [project].version')
}

export default defineConfig({
  define: {
    __APP_VERSION__: JSON.stringify(appVersion),
  },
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
  plugins: [
    vue(),
    Components({
      dts: 'src/components.d.ts',
      dirs: [],
      resolvers: [ElementPlusResolver({ importStyle: 'css' })],
    }),
    tailwindcss(),
  ],
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes('node_modules')) return
          if (id.includes('/element-plus/') || id.includes('/@element-plus/')) {
            return 'element-plus'
          }
          if (
            id.includes('/@vue-flow/')
            || id.includes('/dagre/')
          ) {
            return 'pipeline-graph'
          }
          if (
            id.includes('/markdown-it/')
            || id.includes('/highlight.js/')
          ) {
            return 'content-rendering'
          }
          if (
            id.includes('/vue/')
            || id.includes('/vue-router/')
            || id.includes('/vue-i18n/')
            || id.includes('/@vue/')
          ) {
            return 'vue-vendor'
          }
          if (id.includes('/axios/')) return 'http'
        },
      },
    },
  },
})
