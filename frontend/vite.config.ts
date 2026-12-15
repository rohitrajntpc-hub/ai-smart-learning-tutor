import { fileURLToPath } from 'node:url'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

const envDir = fileURLToPath(new URL('..', import.meta.url))

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, envDir, '')
  const target = 'http://127.0.0.1:' + (env.API_PORT || '8000')
  const proxy = { '/api': target, '/health': target, '/ws/voice': { target, ws: true } }
  return {
    envDir,
    plugins: [react(), tailwindcss()],
    server: { port: Number(env.FRONTEND_PORT || 5173), strictPort: true, proxy },
    preview: { proxy },
  }
})
