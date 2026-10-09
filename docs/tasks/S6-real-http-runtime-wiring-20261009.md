# S6 explicit real HTTP runtime wiring

Status: **PASS_WITH_LIMITATIONS**. Branch `codex/s6-c5-runtime-20261008`, entry
`2d26334cd1949b8eae2eda333eb1e333361cbe74`. Sole implementation writer. The coordinator
explicitly continued the approved Provider development after startup preparation:
complete actual-adapter wiring and offline/simulated validation, keep default closed,
and return a reviewable checkpoint plus the minimum supplier decision packet.
CR-S6-LOCAL-MODEL-001 A1+A2+A3 and CR-S5-RMD-001 A3 remain the development authority.
This does not authorize actual supplier selection, spending, content egress or Key use.

Sources: AGENTS, baseline README and P0 > P1 > P2 > P3 > P4 > P5; CONTEXT and protected
historical PROJECT_STATUS; architecture/access/execution/DoD rules; V1 reuse-first and
S6/S7 plans; approved model CR, model-credentials contract and latest connection and
local-startup records. No public DTO, SQL, permission, dependency, UI or baseline change.
No browser/CUA, Human password/API Key read, service startup, CA import, real model call,
external notification, push or PR. Work stops after this bounded result and handoff.

## Implemented behavior

`ProviderRuntimeConfiguration` now accepts an explicit `real_provider` mode only with
the exact existing `AdmittedHTTPStransport`, a matching reader, TEST, one API process,
no reload and the exact shared database/access/credential service. Setting an arbitrary
transport's evidence label cannot enable it. `SSLKEYLOGFILE`, including an empty value,
rejects real composition even through the Python entry. Default mode remains synthetic;
normal API startup still injects no worker. No new HTTP switch or environment activation.

The private `provider-dispatch/2` operator snapshot explicitly pins real transport, the
`run_real_provider_dispatch` action, project, expiry, exact registry/Analyst Turn map,
nonempty admission set and full canonical hashes of all decoded immutable admissions.
The outer selection hash also covers those admission hashes. This binds the existing
model, policy, credential generation, destination/classification constraints, input,
tariff and budget records; current dynamic egress policy is checked separately. It does
not create admission or grant authority. It is an operator-controlled local file, not
a signature or independent proof of Human approval. Existing private-file FD/ownership/
0700/0600/no-link/size/duplicate-key guards remain. V1 synthetic serialization is unchanged.

Runtime rereads the snapshot and exact immutable admission before activation and each
eligibility check. Wrong mode, missing/replaced snapshot, hash drift, revocation, expiry,
unqualified protocol or stale price closes dispatch. Existing Provider reservation,
single-attempt fence, current authorization latch, credential checks, fixed IP/TLS and
bounded HTTP behavior are reused. No fallback or retry is introduced. Snapshot loss
during response reading retains unknown outcome and its worst-case reservation. Loss
after a successful ledger receipt preserves that accounting but rejects output. Neither
case accepts unauthorized late output as a probe result, assistant message or proposal,
and authority loss during reading is not converted into an ordinary model failure.
Repeated checks cannot make a local file check atomic with a later network write or
recall bytes already sent. Shutdown retains the existing close-and-drain behavior.

The local launcher requires both `--provider-transport real_provider` and
`--provider-snapshot <private-file>` with `--local-state`, plus the independent current
`start_local_api` record. The parent sends only non-secret arguments into the isolated
child. After checking the closed environment, that child validates the private snapshot
before loading private service configuration. It then composes the existing adapter in
the same API lifespan/store. The base profile's synthetic setting remains the default,
not authority for the explicit real-mode override. No executable real snapshot was made.

## Validation and review

The new test fixture executes the actual admitted adapter, destination validation,
pinned connection, HTTPConnection and HTTPResponse; only DNS, SSL context and bottom
socket behavior are simulated. It sends no DNS/TLS/provider traffic. Its synthetic
secret and response use the real branch, so stored `real_provider` labels test branch
provenance only. They are not actual supplier acceptance or real credential evidence.

- 326 offline tests and 43 subtests PASS: private v1/v2 selection, nine CLI cases,
  local launch/preparation, Provider destination/HTTP/protocol/boundary regression.
  Six existing serializer warnings come from intentionally malformed protocol fixtures.
- 125 PostgreSQL tests PASS: 17 new real-adapter cases, 29 connection/lifecycle,
  47 Provider ledger and 32 Analyst Provider regressions. New cases cover shared
  connection/Analyst serial lifespan, exact receipt kind,
  handshake/read snapshot removal or synthetic replacement, admission hash/revocation,
  DNS/private address, peer mismatch, TLS failure, missing opt-in, fake transport label,
  wrong reader, absent snapshot, TLS key logging, Analyst unknown and generic refusal.
- Scoped Ruff/format, strict mypy on six Python files and baseline validation PASS.
  Nine CLI tests also pass when run independently: their `sys.flags` double now retains
  other import flags, correcting a test-order dependency without changing assertions.
  No frontend files changed; browser/visual and real TLS/login
  checks remain unrun. No new SQL requires another migration or backup cycle.
- Independent read-only code/call-chain review found no confirmed P0/P1/P2. It did not
  run tests or read credentials; the execution evidence belongs to the writer's logs.

Ignored evidence uses fresh names: `real-http-offline-final.log`,
`real-http-pg-final.log`, `real-http-types-release.log`, `real-http-style-release.log`,
`real-http-cli-isolated.log`, `real-http-baseline.log` and final protected reports.
Protected41/dirty42, nine archives, five locks and two backups all match their checksum
records. Existing evidence is retained. Unowned 0060/domain/migration drafts remain
untouched/unstaged. There is no unresolved source conflict or confirmed review defect.

## Minimum decision packet before real execution

The Human supplies decisions, never a password or API Key in chat:

1. Supplier/API product, exact desired model/version, account region and official
   endpoint/product reference. Verify capabilities and current API facts from primary
   supplier sources after nomination. The code currently supports only `deepseek-chat/1`
   at the fixed DeepSeek chat endpoint, with an unqualified `deepseek-flash` model literal.
   A different selection needs a bounded compatibility review/change; no generic bypass.
2. Approved currency, total monetary ceiling, maximum attempted requests and expiry,
   explicitly covering the fixed connection probe and one Analyst question. Current
   counters aggregate per admission ID. Partition the total and attempt count across
   the exact admissions so their summed caps fit the approval; a shared budget reference
   does not create a global budget pool. Preserve spent/unknown history on any later
   selection change; replacement is not renewed spending authority. Missing valid tariff
   or current expiry prevents dispatch. No amount or model is chosen by this checkpoint.
3. The exact synthetic question/context permitted to leave the machine, with its Public
   classification and destination/region restrictions. No customer data, retrieval,
   attachment, tools, external actions or broader context is implicitly admitted.

The operator resolves exact Registry/policy revisions, Human grants, source/content hash,
credential generation, approved destination addresses, tariff identity/prices/validity,
per-admission caps and the private v2 snapshot through existing reviewed boundaries.
Those technical IDs are not values for the Human to invent. Approval must bind the exact
set and remain current; creating an operator file cannot supply missing approval.

Actual startup is separately pending: only stat established that the bootstrap input
exists with private metadata. Human completion and dedicated-profile CA import are not
confirmed. Finish the preserved startup sequence and verify TLS/login first. The Human
then enters the actual Key only in the Web credential form and explicitly requests the
admitted probe/Analyst operation. No actual password, Key or service configuration was
read or transferred in this continuation.

Next ready: fixed-commit review and the concrete Human/operator decisions above. This
closes the runtime wiring gap only; real supplier qualification, actual environment
acceptance, Calendar, Agent Runtime, S6/S7 and V1 acceptance remain separate gates.
