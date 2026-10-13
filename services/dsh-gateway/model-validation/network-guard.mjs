import net from 'node:net'
import dns from 'node:dns'
import dgram from 'node:dgram'
import http from 'node:http'
import https from 'node:https'

// blocked counts in-process diagnostic patches only. It is not the sandbox proof.
export const network = { blocked: 0, observation: 'diagnostic-patch' }

function fail(kind) {
  network.blocked += 1
  return Object.assign(new Error('offline_network_blocked'), { code: 'OFFLINE_NETWORK_BLOCKED', kind })
}

function deny(kind) {
  throw fail(kind)
}

net.Socket.prototype.connect = function connect() { deny('tcp') }
net.connect = () => deny('tcp')
net.createConnection = () => deny('tcp')

function dnsFail(kind, callback) {
  const error = fail(kind)
  if (typeof callback === 'function') callback(error)
  else throw error
}

dns.lookup = function lookup(_host, options, callback) {
  dnsFail('dns', typeof options === 'function' ? options : callback)
}
dns.resolve = function resolve(_host, options, callback) {
  dnsFail('dns', typeof options === 'function' ? options : callback)
}
dns.resolve4 = function resolve4(_host, options, callback) {
  dnsFail('dns', typeof options === 'function' ? options : callback)
}
dns.promises.lookup = async () => deny('dns')
dns.promises.resolve = async () => deny('dns')
dns.promises.resolve4 = async () => deny('dns')
if (dns.Resolver) {
  dns.Resolver.prototype.resolve = function resolve(_host, _rrtype, callback) {
    dnsFail('dns-resolver', typeof _rrtype === 'function' ? _rrtype : callback)
  }
}

dgram.createSocket = function createSocket() {
  return {
    send() { deny('udp') },
    connect() { deny('udp') },
    bind() { deny('udp') },
    close() {},
  }
}

http.request = () => deny('http')
http.get = () => deny('http')
https.request = () => deny('https')
https.get = () => deny('https')
