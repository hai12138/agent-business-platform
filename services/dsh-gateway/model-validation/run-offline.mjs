import { createHash } from 'node:crypto'
import { spawn } from 'node:child_process'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { delimiter, join } from 'node:path'
import { tcpDenied } from './os-proof.mjs'

const root = process.argv[2]
const dsh = process.argv[3]
const rolldown = process.argv[4]
const python = process.argv[5]
const node = process.execPath
const validation = join(root, 'services/dsh-gateway/model-validation')
const cache = join(validation, '.cache')
const typescriptDir = join(dsh, 'node_modules/.pnpm/typescript@6.0.3/node_modules/typescript')
const boundary = await tcpDenied()
if (boundary !== 'EPERM') {
  process.stdout.write(JSON.stringify({ id: 'G1-entry', expected: 'EPERM', actual: boundary, imported: false }) + '\n')
  process.exit(1)
}
mkdirSync(cache, { recursive: true })
const bundle = join(cache, 'model-offline.mjs')
const build = spawn(node, [join(validation, 'build.mjs'), validation, bundle, rolldown, dsh, typescriptDir], { stdio: ['ignore', 'pipe', 'pipe'] })
let closureText = ''
let buildError = ''
build.stdout.on('data', chunk => { closureText += chunk })
build.stderr.on('data', chunk => { buildError += chunk })
const buildCode = await new Promise(resolve => build.on('close', resolve))
if (buildCode !== 0) {
  process.stderr.write(buildError)
  process.exit(buildCode || 1)
}
const built = readFileSync(bundle)
const closurePath = join(cache, 'closure.json')
writeFileSync(closurePath, closureText)
const evidence = {
  bundle_sha256: createHash('sha256').update(built).digest('hex'),
  closure: JSON.parse(closureText),
}
const child = spawn(node, [join(validation, 'isolate.mjs'), bundle, join(cache, 'files-v3.json'), python, join(validation, 'validate_analyst.py'), closurePath], {
  cwd: root,
  env: {
    PATH: process.env.PATH,
    PYTHONPATH: [validation, join(root, 'apps/api')].join(delimiter),
    OFFLINE_PYTHON: python,
    OFFLINE_CANONICAL: join(validation, 'canonical_hash.py'),
    PYTHONNOUSERSITE: '1',
  },
  stdio: ['ignore', 'pipe', 'pipe'],
})
let stdout = ''
let stderr = ''
child.stdout.on('data', chunk => { stdout += chunk })
child.stderr.on('data', chunk => { stderr += chunk })
const code = await new Promise(resolve => child.on('close', resolve))
const canary = stdout.includes('fixture-canary-7f3a') || stderr.includes('fixture-canary-7f3a')
writeFileSync(join(cache, 'evidence.json'), JSON.stringify({ ...evidence, exit: code, canary, stdout, stderr }, null, 2))
if (stderr) process.stderr.write(stderr)
process.stdout.write(stdout)
process.exit(canary ? 2 : code ?? 1)
