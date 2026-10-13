import { spawn } from 'node:child_process'
import { dirname, join } from 'node:path'

// The oracle consumes exactly the same JSON bytes as the bridge's Python helper.
// Its output is reduced to a digest; synthetic request/response bodies are not logged.
function pythonResult(input, python, args) {
  return new Promise((resolve, reject) => {
    const child = spawn(python, args, {
      stdio: ['pipe', 'pipe', 'pipe'],
      env: {
        PATH: process.env.PATH ?? '',
        PYTHONPATH: process.env.PYTHONPATH ?? '',
        PYTHONNOUSERSITE: '1',
      },
    })
    let output = ''
    let failed = false
    const fail = () => { failed = true; child.kill('SIGKILL') }
    const timer = setTimeout(fail, 5000)
    child.stdout.on('data', chunk => {
      output += chunk.toString('utf8')
      if (Buffer.byteLength(output) > 256) fail()
    })
    child.stderr.resume()
    child.stdin.on('error', error => { if (error.code !== 'EPIPE') fail() })
    child.on('error', () => { clearTimeout(timer); reject(new Error('oracle_failure')) })
    child.on('close', code => {
      clearTimeout(timer)
      if (failed) reject(new Error('oracle_failure'))
      else resolve({ code, output: output.trim() })
    })
    child.stdin.end(input)
  })
}

async function oracle(value, python, validator) {
  const result = await pythonResult(JSON.stringify(value), python, [validator, 'hash'])
  if (result.code !== 0 || !/^[0-9a-f]{64}$/.test(result.output)) throw new Error('oracle_failure')
  return result.output
}

// canonicalHash is the exported test utility, never the execution port's deadline path.
export async function runG2Regressions({ check, request, deps, ledger, runModel, canonicalHash, setFixture, resetTransport, transport, text, uuid, python, validator }) {
  const analystText = '{"kind":"questions","questions":["What is the operating goal?"]}'
  const analystRequest = (id, context) => request({
    execution_id: uuid(id),
    purpose: 'analyst_generation',
    input: { kind: 'analyst_context', context },
  })

  await check('G2-json-bytes', { matched: true, distinct: true, request: true, output: true }, async () => {
    const numbers = [0.1234567890123456, 0.1234567890123457, 1e16, 1e20, 1e21, 1e-7, -1e-7, -0, Number.MIN_VALUE, Number.MAX_VALUE]
    let matched = true
    for (const n of numbers) matched = (await canonicalHash({ n })) === (await oracle({ n }, python, validator)) && matched
    const sample = analystRequest('a0620001', { n: 1e16, nested: { zero: -0, é: 'β', '𐀀': true } })
    const output = { output: { kind: 'questions', questions: ['What is the operating goal?'] } }
    return {
      matched,
      distinct: (await canonicalHash({ n: numbers[0] })) !== (await canonicalHash({ n: numbers[1] })),
      request: (await canonicalHash(sample)) === (await oracle(sample, python, validator)),
      output: (await canonicalHash(output)) === (await oracle(output, python, validator)),
    }
  })

  await check('G2-json-keys', { markerDistinct: true, prototypeDistinct: true, markerOracle: true, prototypeOracle: true }, async () => {
    const marker = { n: { $f: '3ff0000000000000' } }
    const prototype = JSON.parse('{"__proto__":{"x":1}}')
    const markerHash = await canonicalHash(marker)
    const prototypeHash = await canonicalHash(prototype)
    return {
      markerDistinct: markerHash !== (await canonicalHash({ n: 1 })),
      prototypeDistinct: prototypeHash !== (await canonicalHash({})),
      markerOracle: markerHash === (await oracle(marker, python, validator)),
      prototypeOracle: prototypeHash === (await oracle(prototype, python, validator)),
    }
  })

  const conflicts = [
    ['G2-marker-claim', 'a0620002', { n: 1 }, { n: { $f: '3ff0000000000000' } }],
    ['G2-prototype-claim', 'a0620003', {}, JSON.parse('{"__proto__":{"x":1}}')],
  ]
  for (const [name, id, firstContext, secondContext] of conflicts) {
    await check(name, { firstValid: true, code: 'idempotency_conflict', output: null, added: 0 }, async () => {
      setFixture(async () => text(analystText))
      const book = ledger()
      const first = await runModel(analystRequest(id, firstContext), deps(book))
      resetTransport()
      const second = await runModel(analystRequest(id, secondContext), deps(book))
      return { firstValid: first.content_state === 'analyst_valid', code: second.error?.code ?? null, output: second.output == null ? null : 'unexpected_output', added: transport.simulated }
    })
  }

  await check('G2-non-json-objects', { codes: ['invalid_config', 'invalid_config', 'invalid_config'], sends: 0, refused: true }, async () => {
    setFixture(async () => text(analystText))
    const values = [new Date(0), new Map([['synthetic', true]]), new Set(['synthetic'])]
    const codes = []
    let refused = true
    for (let index = 0; index < values.length; index += 1) {
      try {
        await runModel(analystRequest('a062001' + index, { value: values[index] }), deps(ledger()))
        codes.push('resolved')
        refused = false
      } catch (failure) {
        codes.push(failure?.code ?? null)
        refused = refused && failure !== null && typeof failure === 'object'
          && JSON.stringify(Object.keys(failure).sort()) === JSON.stringify(['code', 'dispatch_count', 'stage'])
          && failure.stage === 'configuration' && failure.dispatch_count === 0
          && !('snapshot_hash' in failure) && Object.isFrozen(failure)
      }
    }
    return { codes, sends: transport.simulated, refused }
  })

  await check('G2-shared-json', { matched: true, valid: true, sends: 1 }, async () => {
    const shared = { synthetic: true }
    const context = { left: shared, right: shared }
    const matched = (await canonicalHash(context)) === (await oracle(context, python, validator))
    setFixture(async () => text(analystText))
    const result = await runModel(analystRequest('a0620020', context), deps(ledger()))
    return { matched, valid: result.content_state === 'analyst_valid', sends: transport.simulated }
  })

  await check('G2-helper-reject', { rejected: true, empty: true }, async () => {
    const invalid = [
      '{"n":1,"n":2}',
      '{"nested":{"n":1,"n":2}}',
      '{"n":NaN}',
      '{"n":Infinity}',
      '{"n":1e309}',
      '[]',
      '{',
      '{"n":"' + 'x'.repeat(1_048_576) + '"}',
    ]
    const results = []
    for (const input of invalid) results.push(await pythonResult(input, python, [join(dirname(validator), 'canonical_hash.py')]))
    return { rejected: results.every(result => result.code === 2), empty: results.every(result => result.output === '') }
  })
}
