import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Dedicated fixture: no personal dotenv, shared proxy, authentication or backend endpoint.
export default defineConfig({ envDir: false, plugins: [react()], server: { host: '127.0.0.1', strictPort: true } });
