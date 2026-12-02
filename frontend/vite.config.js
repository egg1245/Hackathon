import { fileURLToPath } from 'node:url';
import { defineConfig } from 'vite';

const proxy = { '/api': process.env.API_PROXY_TARGET ?? 'http://127.0.0.1:8000' };

export default defineConfig({
  server: { proxy, port: 5173, strictPort: true, watch: { usePolling: true, interval: 300 } },
  preview: { proxy },
  build: {
    rollupOptions: {
      input: {
        dashboard: fileURLToPath(new URL('./index.html', import.meta.url)),
        visualizer: fileURLToPath(new URL('./visualizer/index.html', import.meta.url)),
      },
    },
  },
});
