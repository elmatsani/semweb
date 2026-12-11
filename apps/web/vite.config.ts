import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Saat pengembangan, permintaan /api diteruskan ke FastAPI (apps/api).
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
