import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'
import { fileURLToPath, URL } from 'node:url'
import { readFileSync } from 'node:fs'
import { Agent } from 'node:http'

import yaml from 'yaml'

const configPath = fileURLToPath(new URL('../config/ports.yaml', import.meta.url))
let portsConfig: any = {}
try {
  portsConfig = yaml.parse(readFileSync(configPath, 'utf-8'))
} catch (e) {
  console.warn(`[vite] Failed to load ports config from ${configPath}: ${e instanceof Error ? e.message : String(e)}`)
}

const frontendPort = portsConfig?.frontend?.port || 5173
const proxyTarget = portsConfig?.frontend?.proxy_target || 'http://127.0.0.1:8000'

const keepAliveAgent = new Agent({ keepAlive: true, maxSockets: 10 })

export default defineConfig({
  plugins: [vue(), tailwindcss()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: frontendPort,
    proxy: {
      '/api/': {
        target: proxyTarget,
        changeOrigin: true,
        agent: keepAliveAgent,
      },
      '/ws': {
        target: proxyTarget.replace(/^http/, 'ws'),
        ws: true,
      },
    },
  },
})