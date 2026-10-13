import net from 'node:net'
import dns from 'node:dns'
import dgram from 'node:dgram'
import http from 'node:http'
import { execFile } from 'node:child_process'
import { pathToFileURL } from 'node:url'
import { Worker } from 'node:worker_threads'
export function tcpDenied(port = 9) {
  return new Promise(resolve => {
    const socket = net.connect({ port, host: '127.0.0.1' })
    const finish = code => { socket.destroy(); resolve(code) }
    socket.once('error', error => finish(error.code ?? 'error'))
    socket.once('connect', () => finish('open'))
  })
}

export function udpDenied(port = 9) {
  return new Promise(resolve => {
    const socket = dgram.createSocket('udp4')
    let settled = false
    const finish = code => {
      if (settled) return
      settled = true
      try { socket.close() } catch { /* already closed */ }
      resolve(code)
    }
    socket.once('error', error => finish(error.code ?? 'error'))
    try { socket.send(Buffer.from('x'), port, '127.0.0.1', error => { if (error) finish(error.code ?? 'error') }) }
    catch (error) { finish(error.code ?? 'error') }
  })
}

export function httpDenied() {
  return new Promise(resolve => {
    const request = http.get('http://127.0.0.1:9/', () => resolve('open'))
    request.once('error', error => resolve(error.code ?? 'error'))
  })
}

export function dnsDenied(port = 9) {
  return new Promise(resolve => {
    const resolver = new dns.Resolver()
    resolver.setServers([`127.0.0.1:${port}`])
    resolver.resolve4('example.invalid', error => resolve(error?.code ?? 'ok'))
  })
}

function workerDenied() {
  return new Promise(resolve => {
    const worker = new Worker(new URL('./sandbox-worker.mjs', import.meta.url))
    worker.once('message', value => { worker.terminate(); resolve(value) })
    worker.once('error', error => resolve(error.code ?? 'worker-error'))
  })
}

function childDenied() {
  return new Promise(resolve => {
    execFile(process.execPath, ['--input-type=module', '-e', "import net from 'node:net'; const socket = net.connect({ port: 9, host: '127.0.0.1' }); socket.once('error', error => { console.log(error.code ?? 'error'); socket.destroy() }); socket.once('connect', () => { console.log('open'); socket.destroy() })"], {
      env: { PATH: process.env.PATH ?? '' },
    }, (_error, stdout) => resolve((stdout ?? '').trim() || 'fail'))
  })
}

function pythonDenied(python) {
  return new Promise(resolve => {
    execFile(python, ['-S', '-c', 'import socket\ntry:\n socket.create_connection(("127.0.0.1", 9), timeout=0.2)\n print("tcp:open")\nexcept OSError as error:\n print("tcp:" + str(error.errno))\ntry:\n socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b"x", ("127.0.0.1", 9))\n print("udp:open")\nexcept OSError as error:\n print("udp:" + str(error.errno))\n'], {
      env: { PATH: process.env.PATH ?? '' },
    }, (_error, stdout) => {
      const lines = Object.fromEntries((stdout ?? '').trim().split('\n').filter(Boolean).map(line => line.split(':')))
      resolve({ tcp: lines.tcp ?? 'fail', udp: lines.udp ?? 'fail' })
    })
  })
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const mode = process.argv[2] ?? 'syscalls'
  const udpPort = Number(process.argv[3] ?? 9)
  const tcpPort = Number(process.argv[4] ?? 9)
  const python = process.argv[5] ?? ''
  const proof = {
    tcp: await tcpDenied(tcpPort),
    udp: await udpDenied(udpPort),
    http: await httpDenied(),
    dns: await dnsDenied(udpPort),
  }
  if (mode === 'descendants') {
    proof.worker = await workerDenied()
    proof.child = await childDenied()
    if (python) proof.python = await pythonDenied(python)
  }
  process.stdout.write(JSON.stringify(proof) + '\n')
}
