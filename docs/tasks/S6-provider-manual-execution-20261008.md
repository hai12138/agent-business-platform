# S6 bounded Provider and manual Analyst execution

Status: Provider foundation verified; manual execution integration remains in progress,
after shared credential checkpoint `9d68234` on
`codex/s6-c5-runtime-20261008`. CR-S6-LOCAL-MODEL-001 A1+A2+A3 and CR-S5-RMD-001 A3
approve this development. Real supplier/model/tariff/budget/egress, TLS and identity
operations remain independently unapproved. No real API Key or model call is used.

Scope: operator-admitted TEST/Public synthetic input; immutable exact model/policy/
credential/approval/destination references; durable aggregate money and attempt reservation
before credential resolution; at-most-once calls, unknown retention and receipt source
constraints; job-bound Analyst evidence preserving old test_adapter payload hashes.
Default remains closed. New 0062 is the provider execution ledger; later Analyst evidence
extension will be allocated separately, without editing old migrations. No Calendar or
additional Runtime work, grants, bootstrap expansion, dependency or Figma layout change.

The four Provider drafts may be derived only with the archived original manifests/hashes
retained. Each adopted path must be recorded as an approved exception to protected checks;
all remaining originals/locks/backups must remain byte-identical. `.local` evidence stays
uncommitted. Stop for a new authority/source/permission conflict or failed hard gate.

Validation: pure domain/protocol/destination checks; actual isolated PG source/atomicity/
concurrent-budget/unknown/restore cases; prior credential/Analyst hash regressions; explicit
single-process assembly with injected synthetic transport; scoped types/lint/build. No
browser/visual/live TLS/login/provider claim follows from those tests.

## Provider foundation checkpoint

Implemented five-table 0062 immutable/source/atomic ledger, current Human owner/authority,
exact Registry provider/model/credential and Platform policy binding; aggregate money and
attempt reservation before secret access. All applicable Platform/Business egress policies
and exact revisions participate. The connection probe is fixed server content; Analyst
requires an operator-approved exact context hash and Business revision. Unsupported Policy
quota dimensions fail closed. New claim ownership is at most once; unknown/blocked calls
retain full reservation. Verified historical accounting can complete after revocation while
late results cannot be applied. No public operator-admission route or default admission.

The preserved Provider drafts now return usage and support an explicitly injected pinned
transport. Admitted transport uses one deadline from DNS through TLS, headers and body,
fixed allowed public IPs, peer and normal certificate hostname validation. A bounded daemon
DNS slot contains uninterruptible libc resolution without keys; a timed-out resolver may
remain until libc returns, denying additional DNS work in the meantime. TLS completes before
current authorization and key resolution. Deadline cancellation interrupts base TCP before
closing SSL, avoiding CPython's SSL-shutdown/plaintext fallback race. Archived standalone
wire tests retain their compatibility path; only the admitted transport is eligible for
future actual composition. No retry, proxy, redirect or live network test was added.

Validation: 28 actual PG ledger/execution tests passed, plus 21 supplemental security/history
tests (four overlap; 45 distinct). Ten offline destination/deadline/TLS tests passed, including
controlled TLS cancellation and base-TCP-before-SSL-close interleavings. Existing Provider
boundary/HTTP/DeepSeek regression remains green. Strict mypy checked 11 source files; scoped
Ruff and credential/egress regression are recorded in ignored checkpoint evidence.
Independent read-only review closed three P2 and one P1; no remaining confirmed P0/P1/P2
in the reviewed Provider foundation. Review itself did not run integration tests.

Actual populated backup/restore: admission 2, revocation 1, claim 3, completion 2, Outbox 8;
all five ordered table contents match. Restored digests, immutable guards, passed/unknown/
orphan accounting, sequence continuation and empty-session credential unavailability passed.
Dump SHA-256 `1c2d691fffc2863ab12f86f18b1ce8dfabeb9c2b6595fd7b4a322fed8258c20c`.
Ignored evidence retains exact commands, per-table comparisons, migration hashes and the
new restore target. Original resource state remained unchanged. Restore ran on uncommitted
0062 bytes atop 9d68234; the checkpoint association is recorded after commit.

Four approved Provider source archives remain byte-identical. They are explicitly recorded
as preservation-based derivation exceptions; the other original protected paths, archives,
locks and historical backups remain untouched. 0060 Runtime drafts are excluded.

Remaining: additive Analyst/connection-test receipt evidence and source guards; same-process
worker; concrete closed HTTPS/PKCE/identity startup preparation. Actual certificate trust,
new service startup, nominated Human/grants and exact supplier/model/tariff/budget/egress
remain operator decisions. This checkpoint does not yet provide a real manual model entry.

## Price expiry and revocation window correction — 2026-10-09

Independent review found one P2: price approval could expire during TLS after request
preparation. The admitted path now checks price after TLS, after current-authority
checks before key resolution, and immediately before send. The socket watchdog and
send/read deadline can only shorten, bounded by the price-validity cutoff. Expiry
during TLS or the pre-key authority check reads no key and sends no POST; expiry
during key resolution sends no POST. No actual paid event was observed.

The successful current-authority/workload read establishes eligibility at that
check. Its transaction exit and socket send are not atomic: revocation afterwards
can race with an in-flight request. Accounting is retained, and the separate check
after receipt persistence prevents application of a then-revoked caller's result.
No atomic network revocation or recall of already sent data is claimed.

Validation on 2026-10-08: 89 offline destination/HTTP/protocol tests PASS; six actual
isolated-PG revocation tests PASS, including two controlled final-check-to-send
interleavings; scoped Ruff PASS; strict mypy on three changed source files PASS.
The mypy result was recovered on 2026-10-09 after the local exec outage. No schema
changed, so unrelated migrations and backup/restore were not repeated. Four expiry
and watchdog tests and two PG race tests are new. Independent price/deadline review
reported no remaining confirmed P0/P1/P2 in that correction.

On resumption HEAD remained 3cab5ab; the 41 protected paths, original 42 dirty
entries, nine archives, five locks and two historical backups all matched retained
checksums. The correction remained uncommitted; no command with an unknown write
outcome was replayed. Local HTTPS preparation and additive Analyst integration
continue; actual operator decisions remain pending in
`S6-local-manual-operator-packet-20261008.md`.
