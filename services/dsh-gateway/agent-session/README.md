# DSH agent-session host (CR-PLATFORM-SIMPLIFY-001 D1)

Network-denied DSH child that runs one `ReactLoopAgent` turn. The platform owns every model HTTP call (one
`http_request` frame per step, one provider-ledger claim per step), every tool call (`tool_request`) and
the history (neutral transcript converted to DSH seed events inside the host, system message first). No
shell, filesystem, MCP, ask-user or compaction plugin is mounted; DSH Core is not modified.

## Build (reproducible)

```sh
python bootstrap_build_tools.py --output TOOLS --download   # DSH-locked rolldown 1.1.1 + darwin-arm64 binding, sha512 verified
python build.py --node NODE --dsh DSH_CHECKOUT_AT_ddefc45f --tools TOOLS --output OUT
```

`OUT/agent-session-artifact.json` records the bundle sha256, node path and sandbox profile hash; two builds
from the same inputs give the same bundle. `AgentSessionArtifact` re-verifies bundle and profile hashes on
every turn.

## Run

Used only by `DshAgentSessionWorker` (worker kind `agent_session`, default off, enabled per conversation id by
the launcher allow-list). Offline checks: `apps/api/tests/test_agent_session.py` (`AGENT_SESSION_ARTIFACT` runs
the host integration test; `AGENT_SESSION_NODE/DSH/TOOLS` run the reproducibility test).
