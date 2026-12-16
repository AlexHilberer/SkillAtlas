import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Dev only: the API runs on :8021. In production nginx forwards /api and /auth.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5175, proxy: { '/api': 'http://127.0.0.1:8021', '/auth': 'http://127.0.0.1:8021' } },
})
