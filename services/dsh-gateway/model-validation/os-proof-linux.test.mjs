import assert from 'node:assert/strict'
import test from 'node:test'
import { verifyLinuxNetworkIsolation, verifySandbox } from './os-proof.mjs'

const HEADER = 'Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\tMask\tMTU\tWindow\tIRTT\n'
const LOOPBACK = '00000000000000000000000000000001 01 80 10 80       lo\n'
const readers = (over = {}) => ({ interfaces: () => ['lo'], routes: () => HEADER, inet6: () => LOOPBACK, ...over })

test('only lo, no routes and only the loopback address passes', () => {
  const result = verifyLinuxNetworkIsolation(readers())
  assert.equal(result.pass, true)
  assert.equal(result.method, 'linux-network-isolation')
  assert.deepEqual(result.proof, { interfaces: ['lo'], route_count: 0, inet6_addresses: 1, non_loopback_inet6: 0 })
})
test('a missing or empty if_inet6 means no IPv6', () => {
  assert.equal(verifyLinuxNetworkIsolation(readers({ inet6: () => '' })).pass, true)
})
test('an extra interface fails', () => {
  assert.equal(verifyLinuxNetworkIsolation(readers({ interfaces: () => ['eth0', 'lo'] })).pass, false)
  assert.equal(verifyLinuxNetworkIsolation(readers({ interfaces: () => [] })).pass, false)
})
test('a route fails', () => {
  const route = 'eth0\t00000000\t0102A8C0\t0003\t0\t0\t0\t00000000\t0\t0\t0\n'
  assert.equal(verifyLinuxNetworkIsolation(readers({ routes: () => HEADER + route })).pass, false)
})
test('a non-loopback IPv6 address fails', () => {
  assert.equal(verifyLinuxNetworkIsolation(readers({ inet6: () => LOOPBACK + 'fe800000000000000000000000000001 02 40 20 80     eth0\n' })).pass, false)
})
test('unreadable facts fail closed', () => {
  const result = verifyLinuxNetworkIsolation(readers({ routes: () => { throw new Error('denied') } }))
  assert.equal(result.pass, false)
  assert.equal(result.error, 'proof_unreadable')
})
test('verifySandbox on linux uses the injected readers and ignores python', async () => {
  if (process.platform !== 'linux') return
  assert.equal((await verifySandbox(undefined, { linuxReaders: readers() })).pass, true)
})
