import { spawn } from 'node:child_process'
import { readFileSync, readdirSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { Worker } from 'node:worker_threads'

const OPERATIONS = ['network-outbound', 'network-inbound', 'network-bind']
const QUERY = String.raw`
import ctypes, json, os, sys
try:
    library = ctypes.CDLL('/usr/lib/libsandbox.1.dylib', use_errno=True)
    check = library.sandbox_check
    check.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
    check.restype = ctypes.c_int
    target = int(sys.argv[1])
    operations = ('network-outbound', 'network-inbound', 'network-bind')
    def inspect(pid):
        result = {}
        for operation in operations:
            ctypes.set_errno(0)
            result[operation] = check(pid, operation.encode('ascii'), 0)
        return result
    print(json.dumps({'method': 'sandbox_check', 'target_pid': target,
                      'target': inspect(target), 'python': inspect(os.getpid())}))
except Exception:
    print(json.dumps({'method': 'sandbox_check', 'error': 'query_unavailable'}))
    sys.exit(1)
`

export const cleanEnvironment = () => ({ PATH: '/usr/bin:/bin:/usr/sbin:/sbin' })

// Only the launcher requests a new process group. Killing it cannot affect an
// existing service; descendants keep the inherited OS sandbox.
export function runBounded(command, args, {
  timeoutMs = 3000, maxBytes = 16384, env = cleanEnvironment(), cwd,
  ownProcessGroup = false, spawnProcess = spawn,
} = {}) {
  return new Promise(resolve => {
    let child
    let stdout = ''
    let stderr = ''
    let bytes = 0
    let timedOut = false
    let outputLimited = false
    let completed = false
    let stopping = false
    let timer
    let cleanupTimer
    const finish = (code, signal = null, error = null) => {
      if (completed) return
      completed = true
      clearTimeout(timer)
      clearTimeout(cleanupTimer)
      resolve({ code, signal, error, timed_out: timedOut, output_limited: outputLimited, stdout, stderr })
    }
    const stop = () => {
      if (stopping || completed) return
      stopping = true
      // A broken child must not keep the supervisor waiting for a close event.
      cleanupTimer = setTimeout(() => {
        child?.stdout?.destroy()
        child?.stderr?.destroy()
        child?.unref?.()
        finish(null, 'SIGKILL', 'cleanup_timeout')
      }, 1000)
      try {
        if (ownProcessGroup && child?.pid) process.kill(-child.pid, 'SIGKILL')
        else child?.kill('SIGKILL')
      } catch { /* already exited */ }
    }
    try {
      child = spawnProcess(command, args, { cwd, env, detached: ownProcessGroup, stdio: ['ignore', 'pipe', 'pipe'] })
    } catch { finish(null, null, 'spawn_failed'); return }
    const collect = target => chunk => {
      bytes += Buffer.byteLength(chunk)
      if (bytes > maxBytes) {
        if (!outputLimited) { outputLimited = true; stop() }
        return
      }
      if (target === 'out') stdout += chunk
      else stderr += chunk
    }
    child.stdout.on('data', collect('out'))
    child.stderr.on('data', collect('err'))
    child.once('error', () => finish(null, null, 'spawn_failed'))
    child.once('close', (code, signal) => finish(code, signal))
    timer = setTimeout(() => { timedOut = true; stop() }, timeoutMs)
  })
}

export function policyProofPasses(proof, targetPid) {
  const denied = value => value && typeof value === 'object'
    && Object.keys(value).length === OPERATIONS.length
    && OPERATIONS.every(operation => value[operation] === 1)
  return proof?.method === 'sandbox_check' && proof.target_pid === targetPid
    && denied(proof.target) && denied(proof.python)
}

// FILTER_NONE (0) reads OS policy without creating a socket, resolving a name,
// sending a packet, or opening a listener. Unknown results fail closed.
// The macOS check supports the exact deny-network profile; Linux uses the read-only
// namespace facts above and does not count actual network connections.
const LOOPBACK_V6 = '0'.repeat(31) + '1'
const FILE_READERS = {
  interfaces: () => readdirSync('/sys/class/net'),
  routes: () => readFileSync('/proc/net/route', 'utf8'),
  inet6: () => { try { return readFileSync('/proc/net/if_inet6', 'utf8') } catch (error) { if (error?.code === 'ENOENT') return ''; throw error } },
}

// Linux: the child runs in a network namespace with only loopback. Reads three kernel files; creates no
// socket and does no DNS. Any unreadable or unexpected fact fails closed.
export function verifyLinuxNetworkIsolation(readers = FILE_READERS) {
  try {
    const interfaces = [...readers.interfaces()].map(String).sort()
    const routes = String(readers.routes()).split('\n').slice(1).filter(line => line.trim() !== '')
    const addresses = String(readers.inet6()).split('\n').map(line => line.trim().split(/\s+/)[0]).filter(Boolean)
    const proof = {
      interfaces,
      route_count: routes.length,
      inet6_addresses: addresses.length,
      non_loopback_inet6: addresses.filter(address => address !== LOOPBACK_V6).length,
    }
    const pass = interfaces.length === 1 && interfaces[0] === 'lo' && routes.length === 0 && proof.non_loopback_inet6 === 0
    return { method: 'linux-network-isolation', pass, proof }
  } catch {
    return { method: 'linux-network-isolation', pass: false, error: 'proof_unreadable' }
  }
}

export async function verifySandbox(python, options = {}) {
  if (process.platform === 'linux') return verifyLinuxNetworkIsolation(options.linuxReaders)
  if (process.platform !== 'darwin' || typeof python !== 'string' || !python) {
    return { method: 'sandbox-policy-query', pass: false, error: 'unsupported_query' }
  }
  const result = await runBounded(python, ['-I', '-S', '-c', QUERY, String(process.pid)], options)
  let proof = null
  try { proof = JSON.parse(result.stdout) } catch { /* finite failure below */ }
  return {
    method: 'sandbox-policy-query',
    pass: result.code === 0 && !result.timed_out && !result.output_limited && !result.error && policyProofPasses(proof, process.pid),
    proof,
    execution: { code: result.code, error: result.error, timed_out: result.timed_out, output_limited: result.output_limited },
  }
}

async function verifyWorker(python) {
  return new Promise(resolve => {
    let worker
    let settled = false
    let timer
    const finish = async value => {
      if (settled) return
      settled = true
      clearTimeout(timer)
      let cleanupTimer
      try {
        const cleaned = await Promise.race([
          worker?.terminate().then(() => true, () => false),
          new Promise(resolve => { cleanupTimer = setTimeout(() => resolve(false), 1000) }),
        ])
        if (!cleaned) { worker?.unref(); value = { pass: false, error: 'worker_cleanup_failed' } }
      } finally { clearTimeout(cleanupTimer) }
      resolve(value)
    }
    try { worker = new Worker(new URL('./sandbox-worker.mjs', import.meta.url), { workerData: { python } }) }
    catch { resolve({ pass: false, error: 'worker_start_failed' }); return }
    worker.once('message', value => finish(value))
    worker.once('error', () => finish({ pass: false, error: 'worker_failed' }))
    worker.once('exit', () => { if (!settled) finish({ pass: false, error: 'worker_no_proof' }) })
    timer = setTimeout(() => finish({ pass: false, error: 'worker_timeout' }), 5000)
  })
}

export async function verifyDescendants(python) {
  const current = await verifySandbox(python)
  if (!current.pass) return { method: 'sandbox-policy-query', pass: false, current }
  const [childResult, worker] = await Promise.all([
    runBounded(process.execPath, [fileURLToPath(import.meta.url), 'self', python], { timeoutMs: 5000 }),
    verifyWorker(python),
  ])
  let node = null
  try { node = JSON.parse(childResult.stdout) } catch { /* reject below */ }
  const nodePass = childResult.code === 0 && !childResult.timed_out && !childResult.error && !childResult.output_limited && node?.pass === true
  return { method: 'sandbox-policy-query', pass: nodePass && worker?.pass === true, current, node, worker }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const mode = process.argv[2]
  const proof = mode === 'self' ? await verifySandbox(process.argv[3])
    : mode === 'descendants' ? await verifyDescendants(process.argv[3])
      : { method: 'sandbox-policy-query', pass: false, error: 'invalid_mode' }
  process.stdout.write(JSON.stringify(proof) + '\n')
  process.exit(proof.pass ? 0 : 1)
}
