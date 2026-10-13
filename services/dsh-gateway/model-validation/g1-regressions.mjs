import { EventEmitter } from 'node:events'
import { PassThrough } from 'node:stream'
import { join } from 'node:path'
import { launchOffline } from './launch-offline.mjs'
import { runBounded, verifySandbox } from './os-proof.mjs'

function fakeChild({ output, code = 0, closeOnKill = true } = {}) {
  const child = new EventEmitter()
  child.stdout = new PassThrough()
  child.stderr = new PassThrough()
  child.killed = 0
  child.unreferenced = false
  child.unref = () => { child.unreferenced = true }
  child.kill = () => {
    child.killed += 1
    if (closeOnKill) queueMicrotask(() => child.emit('close', null, 'SIGKILL'))
    return true
  }
  if (output !== undefined) queueMicrotask(() => {
    child.stdout.write(output)
    if (!child.killed) child.emit('close', code, null)
  })
  return child
}

const execution = (code, stdout = '') => ({ code, stdout, stderr: '', error: null, timed_out: false, output_limited: false })

// All child processes below are in-memory EventEmitters. No subprocess,
// socket, DNS lookup, listener, or DSH import is needed for negative coverage.
export async function runG1Regressions({ check, root, dsh, rolldown, python }) {
  const args = [root, dsh, rolldown, python]
  await check('G1-missing-launcher', { exit: 1, calls: 0, imported: false }, async () => {
    let calls = 0
    const rows = []
    const exit = await launchOffline(...args, {
      launcher: join(root, 'services/dsh-gateway/model-validation/.cache/g1-nonexistent-launcher'),
      runProcess: async () => { calls += 1; return execution(0) },
      report: row => rows.push(row),
    })
    return { exit, calls, imported: rows.some(row => row.imported !== false) }
  })
  await check('G1-launcher-refused', { exit: 1, calls: 1, suite: false }, async () => {
    let calls = 0
    let suite = false
    const exit = await launchOffline(...args, {
      runProcess: async (_command, childArgs) => {
        calls += 1
        suite ||= childArgs.some(value => value.endsWith('/run-offline.mjs'))
        return execution(71)
      },
      report: () => {},
    })
    return { exit, calls, suite }
  })
  for (const [name, decision] of [['allowed', 0], ['unknown', -1]]) {
    await check('G1-policy-' + name, { exit: 1, calls: 1, policy: false, suite: false }, async () => {
      const operations = { 'network-outbound': decision, 'network-inbound': 1, 'network-bind': 1 }
      const raw = { method: 'sandbox_check', target_pid: process.pid, target: operations, python: operations }
      const policy = await verifySandbox(python, {
        spawnProcess: () => fakeChild({ output: JSON.stringify(raw) }),
      })
      let calls = 0
      let suite = false
      const exit = await launchOffline(...args, {
        runProcess: async (_command, childArgs) => {
          calls += 1
          suite ||= childArgs.some(value => value.endsWith('/run-offline.mjs'))
          return execution(0, JSON.stringify(policy))
        },
        report: () => {},
      })
      return { exit, calls, policy: policy.pass, suite }
    })
  }
  await check('G1-child-timeout', { timeout: true, killed: 1, signal: 'SIGKILL' }, async () => {
    const child = fakeChild()
    const result = await runBounded('memory-only', [], { timeoutMs: 10, spawnProcess: () => child })
    return { timeout: result.timed_out, killed: child.killed, signal: result.signal }
  })
  await check('G1-child-no-close', { timeout: true, error: 'cleanup_timeout', killed: 1, cleaned: true }, async () => {
    const child = fakeChild({ closeOnKill: false })
    const result = await runBounded('memory-only', [], { timeoutMs: 10, spawnProcess: () => child })
    return { timeout: result.timed_out, error: result.error, killed: child.killed,
      cleaned: child.stdout.destroyed && child.stderr.destroyed && child.unreferenced }
  })
  await check('G1-child-output-limit', { limited: true, killed: 1, retained: 0 }, async () => {
    const child = fakeChild({ output: 'x'.repeat(33) })
    const result = await runBounded('memory-only', [], { maxBytes: 32, spawnProcess: () => child })
    return { limited: result.output_limited, killed: child.killed, retained: result.stdout.length }
  })
}
