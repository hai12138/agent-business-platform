import { createHash } from 'node:crypto'
import { readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { join, dirname } from 'node:path'
import { pathToFileURL } from 'node:url'

const source = process.argv[2]
const output = process.argv[3]
const rolldownPath = process.argv[4]
const dsh = process.argv[5]
const { rolldown } = await import(pathToFileURL(join(rolldownPath, 'dist/index.mjs')).href)

function walk(dir, found = []) {
  for (const name of readdirSync(dir)) {
    if (name === 'node_modules' || name === 'lib' || name === '.git') continue
    const path = join(dir, name)
    if (name === 'package.json') found.push(path)
    else if (statSync(path).isDirectory()) walk(path, found)
  }
  return found
}

const packages = new Map()
for (const file of [...walk(join(dsh, 'packages')), ...walk(join(dsh, 'vendor'))]) {
  const data = JSON.parse(readFileSync(file, 'utf8'))
  if (typeof data.name === 'string') packages.set(data.name, { dir: dirname(file), data })
}

const pnpm = join(dsh, 'node_modules/.pnpm')
const pnpmDirs = readdirSync(pnpm)

function npmPackage(name) {
  const prefix = name.startsWith('@') ? name.slice(1).replace('/', '+') : name
  const dir = pnpmDirs.find(item => item === prefix || item.startsWith(prefix + '@'))
  if (!dir) return undefined
  const root = join(pnpm, dir, 'node_modules', name)
  try {
    return { dir: root, data: JSON.parse(readFileSync(join(root, 'package.json'), 'utf8')) }
  } catch {
    return undefined
  }
}

function entry(pkg) {
  const src = join(pkg.dir, 'src/index.ts')
  try {
    statSync(src)
    return src
  } catch {
    const main = pkg.data.module || pkg.data.main || 'index.js'
    return join(pkg.dir, main)
  }
}

function subpath(pkg, spec) {
  const relative = spec.slice(pkg.data.name.length + 1)
  const candidates = [join(pkg.dir, relative), join(pkg.dir, relative + '.ts'), join(pkg.dir, relative + '.js')]
  return candidates.find(candidate => { try { return statSync(candidate).isFile() } catch { return false } })
}

const seen = new Map()
const bundle = await rolldown({
  input: join(source, 'src/bridge.ts'),
  platform: 'node',
  external: [/^node:/],
  plugins: [{
    name: 'locked-dsh-source',
    resolveId(spec) {
      if (!spec || spec.startsWith('.') || spec.startsWith('\0') || spec.startsWith('node:')) return null
      const workspace = [...packages.keys()].filter(name => spec === name || spec.startsWith(name + '/'))
        .sort((a, b) => b.length - a.length)[0]
      if (workspace) {
        const pkg = packages.get(workspace)
        const resolved = spec === workspace ? entry(pkg) : subpath(pkg, spec)
        if (!resolved) throw new Error('unresolved_workspace:' + spec)
        seen.set(workspace, pkg)
        return resolved
      }
      const pkg = npmPackage(spec.split('/').slice(0, spec.startsWith('@') ? 2 : 1).join('/'))
      if (!pkg) return null
      const name = spec.split('/').slice(0, spec.startsWith('@') ? 2 : 1).join('/')
      const resolved = spec === name ? entry(pkg) : subpath(pkg, spec)
      if (!resolved) return null
      seen.set(name, pkg)
      return resolved
    },
  }],
})
await bundle.write({ file: output, format: 'esm', exports: 'named' })
// Rolldown 1.2.9 leaves standard method decorators in the bundle. Its legacy
// decorator lowering would call Remote(prototype, name, descriptor), which is
// not the signature these decorators implement, and Node 24 cannot parse the
// syntax. The markers only register Typert Gateway metadata; method bodies stay.
const llmVersion = JSON.parse(readFileSync(join(dsh, 'packages/llm/llm/package.json'), 'utf8')).version
let lowered = readFileSync(output, 'utf8').replace(/^[ \t]*@Remote(?:\([^)\n]*\))?[ \t]+/gm, '\t')
lowered = lowered.replace(
  'const { version } = createRequire(import.meta.url)("../package.json");',
  `const version = ${JSON.stringify(llmVersion)};`,
)
if (lowered.includes('@Remote') || lowered.includes('createRequire(')) throw new Error('bundle_lowering_incomplete')
writeFileSync(output, lowered)
const closure = [...seen.values()].map(pkg => ({
  name: pkg.data.name,
  version: pkg.data.version,
  license: pkg.data.license ?? null,
  package_json_sha256: createHash('sha256').update(readFileSync(join(pkg.dir, 'package.json'))).digest('hex'),
}))
process.stdout.write(JSON.stringify(closure))
