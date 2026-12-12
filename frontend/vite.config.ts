import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

// Versión del bundle: la fija el build de Docker (build arg REMAKET_VERSION, el
// commit) y es la misma que la de la API. Con `npm run dev`, "dev": el servidor
// de Vite ya recarga solo y no se avisa de versiones nuevas (ver useNewVersion).
process.env.VITE_APP_VERSION ||= 'dev'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:4004',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
      '/files': {
        target: 'http://localhost:4004',
        changeOrigin: true,
      },
    },
  },
})
