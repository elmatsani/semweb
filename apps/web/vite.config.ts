import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Saat pengembangan, permintaan /api diteruskan ke FastAPI (apps/api).
export default defineConfig({
  plugins: [react()],
  // Tanggal build ditampilkan di footer agar mudah memastikan versi terbaru sudah terpasang.
  define: {
    __BUILD_DATE__: JSON.stringify(new Date().toISOString().slice(0, 16).replace('T', ' ')),
  },
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
