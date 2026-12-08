import { defineConfig } from 'vite';

// The planner service (pipeline/app.py) answers under /api.
export default defineConfig({
  server: { port: 5173, strictPort: true, proxy: { '/api': 'http://127.0.0.1:8000' } },
});
