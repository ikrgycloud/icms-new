import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [react()],
  server: {
    strictPort: true,
    proxy: {
      '/api': { target: process.env.ICMS_DEV_API_TARGET ?? 'http://127.0.0.1:8010' },
    },
  },
});
