import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const uiPort = Number(process.env.POS_UI_PORT || 1420);
const apiPort = Number(process.env.POS_API_PORT || 1421);

export default defineConfig({
  plugins: [react()],
  clearScreen: false,
  server: {
    port: uiPort,
    strictPort: true,
    proxy: {
      '/api': `http://127.0.0.1:${apiPort}`,
    },
  },
  build: {
    target: 'es2022',
    rollupOptions: {
      output: {
        manualChunks: {
          barcodes: ['jsbarcode', 'qrcode'],
          react: ['react', 'react-dom', 'react-router-dom'],
        },
      },
    },
  },
});
