import { createHash } from 'node:crypto'
import { spawn } from 'node:child_process'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { tmpdir } from 'node:os'

const root = process.argv[2]
const dsh = process.argv[3]
const rolldown = process.argv[4]
const python = process.argv[5]
const node = process.execPath
const cache = join(root, 'services/dsh-gateway/model-validation/.cache')
mkdirSync(cache, { recursive: true })
const bundle = join(cache, 'model-offline.mjs')
const build = spawn(node, [join(root, 'services/dsh-gateway/model-validation/build.mjs'), root + '/services/dsh-gateway/model-validation', bundle, rolldown, dsh], { stdio: ['ignore', 'pipe', 'pipe'] })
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
const evidence = {
  bundle_sha256: createHash('sha256').update(built).digest('hex'),
  closure: JSON.parse(closureText),
}
const child = spawn(node, [join(root, 'services/dsh-gateway/model-validation/isolate.mjs'), bundle, join(cache, 'files-v3.json'), python, join(root, 'services/dsh-gateway/model-validation/validate_analyst.py')], {
  cwd: root,
  env: {
    PATH: process.env.PATH,
    PYTHONPATH: join(root, 'apps/api'),
    OFFLINE_PYTHON: python,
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
