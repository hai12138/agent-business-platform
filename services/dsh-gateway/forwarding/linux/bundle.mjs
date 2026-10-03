import { createRequire, isBuiltin } from 'node:module';
import { writeFileSync } from 'node:fs';
import { resolve, join } from 'node:path';
const [source, gate, output, tools] = process.argv.slice(2).map(value => resolve(value));
const require = createRequire(import.meta.url);
const esbuild = require(join(tools, 'node_modules/esbuild'));
if (esbuild.version !== '0.28.1' || process.version !== 'v24.13.0' ||
    process.platform !== 'linux' || process.arch !== 'x64') throw Error('linux_build_pin_mismatch');
const result = await esbuild.build({
  absWorkingDir: source, entryPoints: [join(gate, 'src/gateway.mjs'), join(gate, 'src/worker.mjs')],
  outdir: output, outExtension: { '.js': '.mjs' }, tsconfig: join(source, 'tsconfig.json'),
  platform: 'node', target: 'node24', format: 'esm', bundle: true,
  minifyWhitespace: true, keepNames: true, legalComments: 'inline',
  metafile: true, logLevel: 'silent', write: true,
});
for (const file of Object.values(result.metafile.outputs)) for (const item of file.imports)
  if (item.external && !isBuiltin(item.path)) throw Error('unbundled_runtime_dependency:' + item.path);
writeFileSync(join(output, 'metafile.json'), JSON.stringify(result.metafile));
