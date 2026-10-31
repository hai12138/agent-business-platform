# LiteLLM transport qualification v1

Status: qualification-only under approved CR-LITELLM-QUALIFICATION-001 A–C and its
2026-10-31 Human amendment. This is not a public API, production transport admission,
dependency promotion, model-page option or replacement for the existing DSH contract.

## Two identities

The experiment records the exact gateway image manifest and source commit separately
from the configured upstream provider/model. The gateway has a fixed `localhost`
endpoint inside a new network-none container. The only upstream is an owned synthetic
OpenAI-compatible HTTP server in that same container. A request cannot choose either
endpoint, a provider credential, a callback or another model.

`ProviderAdmission` remains unchanged: its global provider address and HTTPS validation
cannot be satisfied or bypassed by treating this local gateway as the upstream. Any later
production composition requires a separately reviewed transport/current-authority mapping.
Only synthetic credentials and public synthetic input enter this experiment.

## Closed request and observed result

The qualification adapter accepts a stable claim identity, one bounded synthetic user
input and the fixed configured model alias. Request-supplied URL, key, routing, tools,
callbacks, files, knowledge and history fields are rejected before HTTP. It emits one
non-stream completion request with the exact intent JSON schema. The model output remains
data: no work-order operation or Human confirmation is performed.

A successful protocol observation requires HTTP 200, one complete choice with `stop`,
the declared upstream model, the closed intent response, no refusal, a bounded body and
integer prompt/completion/total usage with an exact sum. This bounded profile has nonempty
input and output and requires positive counts; zero-filled defaults cannot establish usage.
Missing, contradictory, truncated or oversized evidence is unknown. A gateway that invents or normalizes missing
upstream usage cannot establish upstream accounting; the independent synthetic server
journal must expose that discrepancy as a failed qualification case.

No measured token count is a price/cost claim. This experiment does not invent zero cost
or map protocol success into an existing platform `ProviderCompletion` without a reviewed
cost and current-authority mapping. The report uses `synthetic_only: true` and
`production_composition: false`.

## Exact-version qualification composition

The selected proxy rewrites response model names and enables a separate model-information
refresh by default. The experiment disables that refresh and fixes the existing internal
raw-model metadata flag inside its closed adapter. Users cannot supply metadata or provider
extra-body fields. A fixed extra-body value preserves explicit `stream: false` at the
synthetic upstream boundary, whose original closed-field assertion remains mandatory.
This internal flag is tied to the measured candidate; it is not represented as a stable
public gateway API or a production transport contract.

Before any provider client cache is created, the isolated bootstrap supplies existing
HTTPX client injection ports with redirects and environment-proxy lookup disabled.
It retains the proxy's original lifespan and yielded state, closes both clients on that
same lifecycle, and fixes one worker without reload. This is test composition, not a
patch to candidate source bytes; other worker modes remain unqualified.

## One dispatch and recovery

A private local experiment journal durably reserves the stable claim before HTTP. A
concurrent or repeated reservation cannot dispatch again, including after process or
gateway restart. This local journal is not a platform migration or replacement ledger.
At most one upstream request is permitted. Retries, fallbacks, continuation, response
caching and health-check traffic are disabled explicitly; actual upstream counts remain
the acceptance evidence. Lost or partial responses remain unknown and cannot justify
another POST. Read-only inspection and a fresh unrelated synthetic claim are distinct.

A supplied synthetic authority port may reject before I/O and revoke after I/O. Such tests
prove the experiment boundary's rejection propagation only. They do not establish actual
platform Human, current grant, model, credential, egress or budget integration. Those
properties remain owned by the existing ProviderExecutionService and must be exercised
through a reviewed composition before formal transport acceptance.

## Isolation, evidence and completion

Each architecture runs separately using its exact manifest. The container has no network
route, published port, host credential/home/socket mount or historical engine connection.
Only the new harness directory is mounted read-only; disposable state is tmpfs. Container
identity, image, ownership label, network, mount, privilege and resource limits are checked
before execution and exact-resource cleanup. The experiment never changes manual TEST.

Retain source/harness hashes, image identities, package inventory, boot/restart time,
finite case results, exact upstream counts and cleanup evidence. Python socket audit
records distinguish blocked network routing from attempted background egress; an audit
absence is not evidence about non-Python native networking. Incomplete package inventories,
signature trust, vulnerabilities, unsupported architectures and unrun cases stay explicit.
A previous qualified LiteLLM runtime does not exist; rollback means removing only the
owned experiment. Passing synthetic cases alone never closes aggregate GATE-DEP-01.
