import { createHash } from 'node:crypto'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { delimiter, join } from 'node:path'
import { runBounded, verifySandbox } from './os-proof.mjs'

const root = process.argv[2]
const dsh = process.argv[3]
const rolldown = process.argv[4]
const python = process.argv[5]
const node = process.execPath
const validation = join(root, 'services/dsh-gateway/model-validation')
const cache = join(validation, '.cache')
const typescriptDir = join(dsh, 'node_modules/.pnpm/typescript@6.0.3/node_modules/typescript')
const boundary = await verifySandbox(python)
if (!boundary.pass) {
  process.stdout.write(JSON.stringify({ id: 'G1-entry', expected: 'denied OS policy', actual: boundary, imported: false }) + '\n')
  process.exit(1)
}
mkdirSync(cache, { recursive: true })
const bundle = join(cache, 'model-offline.mjs')
const build = await runBounded(node, [join(validation, 'build.mjs'), validation, bundle, rolldown, dsh, typescriptDir], { timeoutMs: 60000, maxBytes: 1024 * 1024 })
if (build.code !== 0 || build.error || build.timed_out || build.output_limited) {
  process.stdout.write(JSON.stringify({ id: 'G1-build', code: build.code, error: build.error, timed_out: build.timed_out, output_limited: build.output_limited }) + '\n')
  process.exit(1)
}
const closureText = build.stdout
const built = readFileSync(bundle)
const closurePath = join(cache, 'closure.json')
writeFileSync(closurePath, closureText)
const evidence = {
  bundle_sha256: createHash('sha256').update(built).digest('hex'),
  closure: JSON.parse(closureText),
}
const child = await runBounded(node, [join(validation, 'isolate.mjs'), bundle, join(cache, 'files-v3.json'), python, join(validation, 'validate_analyst.py'), closurePath], {
  cwd: root,
  env: {
    PATH: '/usr/bin:/bin:/usr/sbin:/sbin',
    PYTHONPATH: [validation, join(root, 'apps/api')].join(delimiter),
    OFFLINE_PYTHON: python,
    OFFLINE_CANONICAL: join(validation, 'canonical_hash.py'),
    PYTHONNOUSERSITE: '1',
  },
  timeoutMs: 120000,
  maxBytes: 4 * 1024 * 1024,
})
const { stdout, stderr } = child
const code = child.code === 0 && !child.error && !child.timed_out && !child.output_limited ? 0 : 1
const canary = stdout.includes('fixture-canary-7f3a') || stderr.includes('fixture-canary-7f3a')
writeFileSync(join(cache, 'evidence.json'), JSON.stringify({ ...evidence, boundary, exit: code, canary, timeout: child.timed_out, stdout, stderr }, null, 2))
if (stderr) process.stderr.write(stderr)
process.stdout.write(stdout)
process.exit(canary ? 2 : code ?? 1)
