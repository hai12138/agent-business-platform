// Build-only: esbuild is already present in the frozen upstream lock, never a runtime dependency.
import { createRequire, builtinModules } from 'node:module';
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve, join } from 'node:path';
const [source, gate, output, tools] = process.argv.slice(2).map(value => resolve(value));
const require = createRequire(import.meta.url);
const buildRoot = join(tools, 'node_modules/esbuild');
const esbuild = require(buildRoot);
if (esbuild.version !== '0.28.1' || process.version !== 'v24.13.0') throw Error('build_pin_mismatch');
const result = await esbuild.build({
  absWorkingDir: source,
  entryPoints: [join(gate, 'src/gateway.mjs'), join(gate, 'src/worker.mjs')],
  outdir: output, outExtension: { '.js': '.mjs' },
  tsconfig: join(source, 'tsconfig.json'),
  platform: 'node', target: 'node24', format: 'esm', bundle: true,
  minifyWhitespace: true, keepNames: true, legalComments: 'inline',
  metafile: true, logLevel: 'silent', write: true,
});
for (const file of Object.values(result.metafile.outputs)) {
  for (const item of file.imports) {
    if (item.external && !builtinModules.includes(item.path.replace(/^node:/, '')))
      throw Error('unbundled_runtime_dependency:' + item.path);
  }
}
writeFileSync(join(output, 'metafile.json'), JSON.stringify(result.metafile));
// Exact tool package metadata is read by the Python packaging boundary as provenance.
JSON.parse(readFileSync(join(buildRoot, 'package.json'), 'utf8'));
