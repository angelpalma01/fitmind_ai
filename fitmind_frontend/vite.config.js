import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Vite config — proxy para evitar CORS en desarrollo
// /api → http://localhost:8000 (API FastAPI)
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      // Todas las peticiones a /api/... se redirigen a la API FastAPI
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''), // Quita el /api del path
      },
    },
  },
})
