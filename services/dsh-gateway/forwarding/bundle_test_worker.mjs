// Offline test build only; the production artifact/provenance gate remains separate.
import { createRequire, isBuiltin } from 'node:module';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
const [source, output, tools] = process.argv.slice(2).map(value => resolve(value));
const require = createRequire(import.meta.url);
const esbuild = require(join(tools, 'node_modules/esbuild'));
if (esbuild.version !== '0.28.1' || process.version !== 'v24.13.0') throw Error('build_pin_mismatch');
const result = await esbuild.build({
  absWorkingDir: source, entryPoints: ['./src/worker.mjs', './test_tools.mjs'].map(name =>
    fileURLToPath(new URL(name, import.meta.url))),
  outdir: join(output, 'runtime'), outbase: fileURLToPath(new URL('./', import.meta.url)),
  outExtension: { '.js': '.mjs' }, tsconfig: join(source, 'tsconfig.json'),
  platform: 'node', target: 'node24', format: 'esm', bundle: true,
  minifyWhitespace: true, keepNames: true, legalComments: 'inline',
  metafile: true, logLevel: 'silent', write: true,
});
for (const file of Object.values(result.metafile.outputs)) for (const item of file.imports)
  if (item.external && !isBuiltin(item.path))
    throw Error('unbundled_runtime_dependency:' + item.path);
