import { createHash } from 'node:crypto'
import { readFileSync as readOut, readdirSync, readFileSync, statSync } from 'node:fs'
import { join, dirname, relative } from 'node:path'
import { pathToFileURL } from 'node:url'

const source = process.argv[2]
const output = process.argv[3]
const rolldownPath = process.argv[4]
const dsh = process.argv[5]
const typescriptDir = process.argv[6]
if (!typescriptDir) {
  throw new Error('missing locked typescript@6.0.3 directory from the DSH pnpm store')
}
const { rolldown } = await import(pathToFileURL(join(rolldownPath, 'dist/index.mjs')).href)
const ts = (await import(pathToFileURL(join(typescriptDir, 'lib/typescript.js')).href)).default
const typescriptPackage = JSON.parse(readFileSync(join(typescriptDir, 'package.json'), 'utf8'))
if (typescriptPackage.version !== '6.0.3') throw new Error('typescript_version_mismatch:' + typescriptPackage.version)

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

const lockText = readFileSync(join(dsh, 'pnpm-lock.yaml'), 'utf8')
const importerDeps = new Map()
let section = ''
let importer = ''
let dep = ''
for (const line of lockText.split('\n')) {
  if (line === 'importers:') { section = 'importers'; importer = ''; continue }
  if (line === 'packages:') { section = 'packages'; importer = ''; continue }
  if (section !== 'importers') continue
  if (/^  \S.*:$/.test(line)) { importer = line.slice(2, -1).replaceAll("'", ''); dep = ''; continue }
  const depMatch = line.match(/^ {6}([^ ].*):$/)
  if (depMatch) { dep = depMatch[1].replaceAll("'", ''); continue }
  const versionMatch = line.match(/^ {8}version: (.+)$/)
  if (versionMatch && importer && dep && !versionMatch[1].startsWith('link:')) {
    const versions = importerDeps.get(importer) ?? new Map()
    versions.set(dep, versionMatch[1].split('(')[0])
    importerDeps.set(importer, versions)
  }
}

const pnpm = join(dsh, 'node_modules/.pnpm')
const pnpmDirs = readdirSync(pnpm)

function lockedVersion(name, importer) {
  if (importer) {
    const rel = relative(dsh, importer)
    const candidates = [...importerDeps.keys()].filter(key => rel === key || rel.startsWith(key + '/')).sort((a, b) => b.length - a.length)
    const direct = candidates.map(key => importerDeps.get(key).get(name)).find(Boolean)
    if (direct) return direct
  }
  const found = new Set()
  for (const versions of importerDeps.values()) if (versions.has(name)) found.add(versions.get(name))
  if (found.size === 1) return [...found][0]
  throw new Error('lock_version_missing:' + name + ':' + [...found].join(','))
}

function npmPackage(name, importer) {
  const version = lockedVersion(name, importer)
  if (!version) throw new Error('lock_version_missing:' + name)
  const prefix = (name.startsWith('@') ? name.slice(1).replace('/', '+') : name) + '@' + version
  const matches = pnpmDirs.filter(item => item === prefix || item.startsWith(prefix + '_'))
  if (matches.length !== 1) throw new Error('lock_dir_ambiguous:' + name + ':' + matches.join(','))
  const root = join(pnpm, matches[0], 'node_modules', name)
  const data = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'))
  if (data.version !== version) throw new Error('version_mismatch:' + name)
  return { dir: root, data }
}

function entry(pkg) {
  const src = join(pkg.dir, 'src/index.ts')
  try { statSync(src); return src } catch { return join(pkg.dir, pkg.data.module || pkg.data.main || 'index.js') }
}

function subpath(pkg, spec) {
  const rest = spec.slice(pkg.data.name.length + 1)
  return [join(pkg.dir, rest), join(pkg.dir, rest + '.ts'), join(pkg.dir, rest + '.js'), join(pkg.dir, rest, 'index.ts')]
    .find(candidate => { try { return statSync(candidate).isFile() } catch { return false } })
}

const seen = new Map()
const sources = []
const attribution = []
const bundle = await rolldown({
  input: join(source, 'src/agent-host.ts'),
  platform: 'node',
  external: [/^node:/],
  plugins: [{
    name: 'locked-dsh-source',
    resolveId(spec, importer) {
      if (!spec || spec.startsWith('.') || spec.startsWith('\0') || spec.startsWith('node:')) return null
      const workspace = [...packages.keys()].filter(name => spec === name || spec.startsWith(name + '/')).sort((a, b) => b.length - a.length)[0]
      if (workspace) {
        const pkg = packages.get(workspace)
        const resolved = spec === workspace ? entry(pkg) : subpath(pkg, spec)
        if (!resolved) throw new Error('unresolved_workspace:' + spec)
        seen.set(workspace, pkg)
        return resolved
      }
      const name = spec.split('/').slice(0, spec.startsWith('@') ? 2 : 1).join('/')
      if (!name || name.startsWith('/') || name.startsWith('\0')) return null
      const pkg = npmPackage(name, importer)
      const resolved = spec === name ? entry(pkg) : subpath(pkg, spec)
      if (!resolved) throw new Error('unresolved_npm:' + spec)
      seen.set(name, pkg)
      return resolved
    },
  }, {
    name: 'typescript-standard-decorators',
    transform(code, id) {
      if (!id.endsWith('.ts') && !id.endsWith('.mts')) return null
      const bytes = readFileSync(id)
      sources.push({ path: relative(dsh, id), sha256: createHash('sha256').update(bytes).digest('hex') })
      let text = code
      const marker = 'createRequire(import.meta.url)('
      if (text.includes(marker) && text.includes('package.json')) {
        const manifestPath = join(dirname(id), '..', 'package.json')
        const manifestBytes = readFileSync(manifestPath)
        const manifest = JSON.parse(manifestBytes.toString('utf8'))
        text = text.replace(/createRequire\(import\.meta\.url\)\((['"])\.\.\/package\.json\1\)/, JSON.stringify({ version: manifest.version }))
        attribution.push({
          package_json: relative(dsh, manifestPath),
          version: manifest.version,
          sha256: createHash('sha256').update(manifestBytes).digest('hex'),
        })
      }
      const compiled = ts.transpileModule(text, {
        fileName: id,
        compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ESNext },
      })
      if (compiled.diagnostics?.length) throw new Error('typescript_diagnostic:' + id)
      return { code: compiled.outputText }
    },
  }],
})
await bundle.write({ file: output, format: 'esm', exports: 'named' })
const emitted = readOut(output, 'utf8')
if (/^[ \t]*@Remote\b/m.test(emitted)) throw new Error('decorator_syntax_left_in_bundle')
if (!emitted.includes('__esDecorate')) throw new Error('standard_decorator_helper_missing')
const closure = {
  typescript: {
    name: 'typescript',
    version: typescriptPackage.version,
    package_json_sha256: createHash('sha256').update(readFileSync(join(typescriptDir, 'package.json'))).digest('hex'),
  },
  attribution,
  packages: [...seen.values()].map(pkg => ({
    name: pkg.data.name,
    version: pkg.data.version,
    license: pkg.data.license ?? null,
    package_json_sha256: createHash('sha256').update(readFileSync(join(pkg.dir, 'package.json'))).digest('hex'),
  })),
  sources,
}
process.stdout.write(JSON.stringify(closure))
