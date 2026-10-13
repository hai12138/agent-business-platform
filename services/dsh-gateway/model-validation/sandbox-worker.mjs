import net from 'node:net'
import { parentPort } from 'node:worker_threads'

const socket = net.connect({ port: 9, host: '127.0.0.1' })
socket.once('error', error => {
  parentPort.postMessage(error.code ?? 'error')
  socket.destroy()
})
socket.once('connect', () => {
  parentPort.postMessage('open')
  socket.destroy()
})
