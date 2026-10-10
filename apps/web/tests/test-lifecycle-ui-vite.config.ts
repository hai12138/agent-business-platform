import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// No dotenv, shared proxy or user profile. This entry is browser-test-only.
export default defineConfig({ envDir: false, plugins: [react(), {
  name: 'test-lifecycle-fixture-navigation',
  configureServer(server) {
    server.middlewares.use((request, _response, next) => {
      const [path, query] = (request.url ?? '').split('?');
      if (/^\/(agents|testing|businesses)(\/|$)/.test(path)) {
        request.url = '/tests/test-lifecycle-ui-fixture.html' + (query ? '?' + query : '');
      }
      next();
    });
  },
}], server: { host: '127.0.0.1', strictPort: true } });
