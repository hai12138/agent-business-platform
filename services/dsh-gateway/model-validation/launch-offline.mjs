import { createHash } from 'node:crypto'
import { accessSync, constants, readFileSync } from 'node:fs'
import { isAbsolute, join } from 'node:path'
import { pathToFileURL } from 'node:url'
import { cleanEnvironment, runBounded } from './os-proof.mjs'

const PROFILE = '(version 1)\n(allow default)\n(deny network*)\n'

// No sockets or listeners are needed to establish or inspect this boundary.
// Dependencies are injectable only for pure-memory negative launcher tests.
export async function launchOffline(root, dsh, rolldown, python, {
  launcher = '/usr/bin/sandbox-exec', runProcess = runBounded,
  report = row => process.stdout.write(JSON.stringify(row) + '\n'),
} = {}) {
  if (![root, dsh, rolldown, python].every(value => typeof value === 'string' && isAbsolute(value))) {
    report({ id: 'G1-launcher', pass: false, error: 'absolute_arguments_required', imported: false })
    return 1
  }
  const validation = join(root, 'services/dsh-gateway/model-validation')
  const profilePath = join(validation, 'deny-network.sb')
  let profile
  try {
    accessSync(launcher, constants.X_OK)
    profile = readFileSync(profilePath, 'utf8')
    if (profile !== PROFILE) throw new Error('profile_mismatch')
  } catch {
    report({ id: 'G1-launcher', pass: false, error: 'launcher_or_profile_unavailable', imported: false })
    return 1
  }
  const env = cleanEnvironment()
  const proofRun = await runProcess(launcher, ['-f', profilePath, process.execPath,
    join(validation, 'os-proof.mjs'), 'descendants', python], {
    env, timeoutMs: 15000, maxBytes: 16384, ownProcessGroup: true,
  })
  let proof = null
  try { proof = JSON.parse(proofRun.stdout) } catch { /* fail closed */ }
  const verified = proofRun.code === 0 && !proofRun.error && !proofRun.timed_out
    && !proofRun.output_limited && proof?.method === 'sandbox-policy-query' && proof.pass === true
  report({ id: 'G1-policy', pass: verified, proof,
    execution: { code: proofRun.code, error: proofRun.error, timed_out: proofRun.timed_out }, imported: false })
  if (!verified) return 1

  const suite = await runProcess(launcher, ['-f', profilePath, process.execPath,
    join(validation, 'run-offline.mjs'), root, dsh, rolldown, python], {
    env, timeoutMs: 180000, maxBytes: 4 * 1024 * 1024, ownProcessGroup: true,
  })
  if (suite.stdout) process.stdout.write(suite.stdout)
  if (suite.stderr) process.stderr.write(suite.stderr)
  const pass = suite.code === 0 && !suite.error && !suite.timed_out && !suite.output_limited
  report({ id: 'G1-launcher', launcher, profile: 'deny-network.sb',
    profile_sha256: createHash('sha256').update(profile).digest('hex'),
    proof_kind: 'sandbox-policy-query', suite_exit: suite.code, timed_out: suite.timed_out, pass })
  return pass ? 0 : 1
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  process.exit(await launchOffline(...process.argv.slice(2, 6)))
}
