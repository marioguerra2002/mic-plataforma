import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// En desarrollo, /api se envía al backend sin el prefijo, igual que hace nginx en producción.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': { target: process.env.MIC_API ?? 'http://localhost:8000', rewrite: (r) => r.replace(/^\/api/, '') } } },
})
