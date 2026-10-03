import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Dedicated fixture: no personal dotenv, shared proxy, authentication or backend endpoint.
export default defineConfig({ envDir: false, plugins: [react(), {
  name: 's5-fixture-navigation',
  configureServer(server) {
    server.middlewares.use((request, _response, next) => {
      const [path, query] = (request.url ?? '').split('?');
      if (path === '/testing' || path === '/my-work' || path.startsWith('/h5/instances/')) {
        request.url = '/tests/s5-remediation-fixture.html' + (query ? '?' + query : '');
      }
      next();
    });
  },
}], server: { host: '127.0.0.1', strictPort: true } });
