import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In development the API runs on :8000 and Vite proxies /api to it.
// In production FastAPI serves the built files from web/dist, so the app and API share one origin
// (that is also what the Rhino panel loads).
export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
})
