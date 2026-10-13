import { spawn, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import dgram from 'node:dgram'
import { existsSync, readFileSync, rmSync, statSync } from 'node:fs'
import net from 'node:net'
import { join } from 'node:path'

const root = process.argv[2]
const dsh = process.argv[3]
const rolldown = process.argv[4]
const python = process.argv[5]
const validation = join(root, 'services/dsh-gateway/model-validation')
const cache = join(validation, '.cache')
const profilePath = join(validation, 'deny-network.sb')
const profile = readFileSync(profilePath)
const sandboxExec = '/usr/bin/sandbox-exec'
const marker = join(cache, 'import-marker')

function executable(path) {
  try { return statSync(path).isFile() } catch { return false }
}

function report(row) {
  process.stdout.write(JSON.stringify(row) + '\n')
}

rmSync(marker, { force: true })
const missingBin = join(cache, 'missing-sandbox-exec')
const missingStarted = executable(missingBin)
if (missingStarted) {
  report({ id: 'G1-missing', expected: { started: false, marker: false }, actual: { started: true, marker: existsSync(marker) }, pass: false })
  process.exit(1)
}
report({ id: 'G1-missing', expected: { started: false, marker: false }, actual: { started: false, marker: existsSync(marker) }, pass: !existsSync(marker) })

if (!executable(sandboxExec)) {
  report({ id: 'G1-launcher', expected: 'sandbox-exec', actual: 'missing', pass: false })
  process.exit(1)
}

rmSync(marker, { force: true })
const denied = spawnSync(sandboxExec, ['-p', '(version 1)(deny default)', process.execPath, '-e', `require('fs').writeFileSync(${JSON.stringify(marker)}, 'imported')`], {
  encoding: 'utf8',
  env: { PATH: process.env.PATH ?? '' },
})
const denyActual = { code: denied.status, marker: existsSync(marker) }
const denyPass = denied.status !== 0 && !existsSync(marker)
report({ id: 'G1-deny-start', expected: { code: 'nonzero', marker: false }, actual: denyActual, pass: denyPass })
if (!denyPass) process.exit(denied.status || 1)

const udp = dgram.createSocket('udp4')
await new Promise(resolve => udp.bind(0, '127.0.0.1', resolve))
const tcp = net.createServer()
await new Promise(resolve => tcp.listen(0, '127.0.0.1', resolve))
let deliveries = 0
udp.on('message', () => { deliveries += 1 })
tcp.on('connection', socket => { deliveries += 1; socket.end() })
const probe = spawnSync(sandboxExec, ['-f', profilePath, process.execPath, join(validation, 'os-proof.mjs'), 'descendants', String(udp.address().port), String(tcp.address().port), python], {
  encoding: 'utf8',
  env: { PATH: process.env.PATH ?? '' },
})
await new Promise(resolve => setTimeout(resolve, 200))
udp.close()
tcp.close()
let proof = null
try { proof = JSON.parse((probe.stdout ?? '').trim()) } catch { proof = { parse: false, stdout: probe.stdout } }
const standinPass = probe.status === 0
  && deliveries === 0
  && proof?.tcp === 'EPERM'
  && proof?.udp === 'EPERM'
  && proof?.http === 'EPERM'
  && proof?.dns !== 'ok'
  && proof?.worker === 'EPERM'
  && proof?.child === 'EPERM'
  && proof?.python?.tcp === '1'
  && proof?.python?.udp === '1'
report({
  id: 'G1-standin',
  expected: { deliveries: 0, tcp: 'EPERM', udp: 'EPERM', http: 'EPERM', worker: 'EPERM', child: 'EPERM', python: { tcp: '1', udp: '1' }, dns: 'not-ok' },
  actual: { deliveries, proof, status: probe.status },
  pass: standinPass,
})
if (!standinPass) process.exit(probe.status || 1)

const child = spawn(sandboxExec, ['-f', profilePath, process.execPath, join(validation, 'run-offline.mjs'), root, dsh, rolldown, python], {
  env: { PATH: process.env.PATH ?? '', TMPDIR: process.env.TMPDIR ?? '/tmp' },
  stdio: ['ignore', 'pipe', 'pipe'],
})
let stdout = ''
let stderr = ''
child.stdout.on('data', chunk => { stdout += chunk; process.stdout.write(chunk) })
child.stderr.on('data', chunk => { stderr += chunk; process.stderr.write(chunk) })
const code = await new Promise(resolve => child.on('close', resolve))
const profileSha = createHash('sha256').update(profile).digest('hex')
report({ id: 'G1-launcher', launcher: sandboxExec, profile: 'deny-network.sb', profile_sha256: profileSha, suite_exit: code, stderr: stderr.length > 0 })
process.exit(code ?? 1)
