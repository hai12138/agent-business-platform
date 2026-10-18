/** Build static real-component fixtures for browser scroll checks without a server or API. */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const web = path.join(root, 'apps/web');
const label = process.argv[2] ?? 'current';
assert(/^[a-z0-9-]+$/.test(label));
const output = path.join(root, '.local/demo8-layout', label);
fs.mkdirSync(output, { recursive: true });
const { build } = await import(pathToFileURL(path.join(web, 'node_modules/vite/dist/node/index.js')).href);
const react = (await import(pathToFileURL(path.join(web, 'node_modules/@vitejs/plugin-react/dist/index.js')).href)).default;
await build({ root: web, configFile: false, envDir: false, envPrefix: 'UNUSED_', plugins: [react()],
  define: { 'import.meta.env.VITE_DATA_MODE': JSON.stringify('mock') }, ssr: { noExternal: true },
  build: { ssr: 'tests/demo8-dashboard-fixture.tsx', outDir: path.join(output, 'bundle'), emptyOutDir: false,
    rollupOptions: { output: { entryFileNames: 'fixture.mjs' } } },
});
// SSR skips effects; fail if a future component attempts a request during rendering.
globalThis.fetch = () => { throw new Error('Network is forbidden in layout fixtures'); };
const { renderFixture } = await import(pathToFileURL(path.join(output, 'bundle/fixture.mjs')).href);
const sheets = ['features/dashboard.css', 'styles.css', 'ui/foundation.css', 'ui/motion.css', 'ui/workspaces.css', 'ui/responsive.css'];
const css = sheets.map(name => fs.readFileSync(path.join(web, 'src', name), 'utf8')).join('\n');
for (const state of ['empty', 'filled', 'denied', 'error']) {
  const markup = renderFixture(state).replace(/(?:src|href)="(\/assets\/[^" ]+)"/g, (attribute, asset) => {
    const content = fs.readFileSync(path.join(web, 'public', asset));
    const mime = asset.endsWith('.svg') ? 'image/svg+xml' : 'image/png';
    return attribute.replace(asset, `data:${mime};base64,${content.toString('base64')}`);
  });
  const html = '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width,initial-scale=1">' +
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:; form-action \'none\'">' +
    `<title>DEMO-8 ${state}（隔离合成）</title><style>${css}</style></head><body><div id="root">${markup}</div></body></html>`;
  const file = path.join(output, `${state}.html`); fs.writeFileSync(file, html);
  console.log(file);
}
