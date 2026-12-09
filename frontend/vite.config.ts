import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// http://vite.dev/config/
export default defineConfig({
  envDir: '..',
  plugins: [react()],
})
