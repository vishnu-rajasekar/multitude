import react from '@vitejs/plugin-react'
import { resolve } from 'node:path'
import { defineConfig } from 'vite'

// In development the API runs on :8000 and Vite proxies /api to it.
// In production FastAPI serves the built files from web/dist, so the app and API share one origin
// (that is also what the Rhino panel loads). Three pages: the app, the printable decision sheet and the workflow chart.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
  build: {
    rolldownOptions: {
      input: { main: resolve(__dirname, 'index.html'), sheet: resolve(__dirname, 'sheet.html'),
        workflow: resolve(__dirname, 'workflow.html') },
    },
  },
})
