# D0 spike: DSH ReactLoopAgent as a hosted multi-turn agent (offline, fake model)

Feasibility spike only. Nothing here is deployed or imported by the platform. DSH Core is untouched; the
child is a bundle of public DSH entrypoints built from the pinned checkout
(`dsh-v0.1.6-alpha.2`, commit `ddefc45fbc7f8e46dd73185e68295696d1297887`).

## What it proves
- `src/agent-host.ts`: Cordis composition `LlmRuntime + SessionStore + SessionProjectionRegistry + SystemPrompt +
  ToolRuntime + AgentRegistry + AgentLoop` with the DeepSeek adapter. No shell, filesystem, MCP, ask-user, compaction,
  persistence or subagent plugin is mounted.
- Tools come from the `start` frame (name, description, raw JSON Schema); `execute()` sends `tool_request` to the
  parent and returns the parent's JSON.
- `globalThis.fetch` is replaced: every model step is exactly one `http_request` frame (URL + body) answered by the
  parent (credential is a placeholder that never leaves the child).
- Prior history is passed as `seed` (session events recorded from the previous turn's `session/event` feed).
- `cancel` frame aborts the active turn (mid model stream and mid tool call).
- Child runs under `sandbox-exec -f deny-network.sb` with an empty environment (macOS adds only
  `__CF_USER_TEXT_ENCODING`); a real `net.connect` to the parent's loopback port is refused (EPERM).

## Run
Prerequisites: macOS, Node 24.13.0, a Python 3.12 interpreter, the DSH checkout (with `node_modules`) and a
darwin rolldown (the DSH checkout only installs the win32 binding; the spike used rolldown 1.2.2 from another
project as a build tool only).

```sh
export NODE=/path/to/node-v24.13.0/bin/node
export DSH=/path/to/deepseek-harness            # checkout at ddefc45f
export ROLLDOWN=/path/to/node_modules/.pnpm/rolldown@1.2.2/node_modules/rolldown
mkdir -p out
$NODE build.mjs "$PWD" out/agent-host.mjs "$ROLLDOWN" "$DSH" "$DSH/node_modules/.pnpm/typescript@6.0.3/node_modules/typescript" > out/closure.json
python harness.py "$NODE"          # prints a JSON report and RESULT PASS
```

`build.mjs` is a copy of `../model-validation/build.mjs` with the entry changed to `src/agent-host.ts`.
Two consecutive builds produce a byte-identical bundle (sha256 `aac60f98…`, 822,586 bytes, 27 packages, 192 source
files in `closure.json`; the closure listing's order differs between runs, the bundle does not).
