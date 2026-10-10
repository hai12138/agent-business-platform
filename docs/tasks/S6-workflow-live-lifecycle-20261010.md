# Explicit Workflow launcher and real lifecycle qualification

Status: PASS_WITH_LIMITATIONS. Starting main checkpoint: `c7737dd`.

The Human continuation requests Runtime implementation after shared metadata integration.
Sources are AGENTS, canonical README, Architecture/Dependency/Technology/V1 DoD baselines,
V1 reuse-first and S6/S7 plans, runtime-dispatch-admission.v1, and the previous 97-test
`S6-workflow-lifecycle-composition-20261010.md` checkpoint. Ordinary interface wiring is
within this authorization; no new public contract, permission, migration or dependency
promotion is proposed. Original dirty paths, archives, locks and backups remain protected.

Scope: forward an explicitly supplied WorkflowRuntimeConfiguration through the existing
verified single-process HTTPS launcher, default None. Do not discover credentials, add
environment variables, relax the separate manual 55434/realm/TLS profile, or start work
at construction. The production factory retains exact TEST/store/engine admission.

Extend the existing isolated Flowable smoke entry with a distinct production-lifespan
gate. Use the pinned ARM development overlay, a fresh project and generated synthetic
credentials, loopback REST, no image pull and retained owned volumes. Tests use actual
production factory/HTTP/lifespan, real isolated PostgreSQL/Casbin and the real bounded
REST adapter. Only external identity verification is synthetic. Verify enqueue, deployment,
start, Human Task observation/completion, public history, app restart, response-loss
reconciliation with one external effect and revoke-before-dispatch with zero effect.
No direct platform state advancement, engine database access, v5/plugin/Calendar/S4/model
or Knowledge execution is permitted. Workflow completion is not Business success.

Acceptance requires new real tests with zero skips, source hashes, cleanup evidence,
launcher/unit/static checks, independent review, protection verification and a local
checkpoint. A failed gate is retained, not weakened. Rollback omits the explicit optional
configuration and preserves journals. This does not enable the manual deployment, verify
browser TLS/SSO, or qualify Gateway topology. Subsequent Agent delivery still requires
persistent attempt/unknown-outcome facts and a separately verified Linux/Mac topology.

## Verified result

The trusted launcher forwards the optional configuration without reading engine settings
or starting work during construction. The closed manual CLI remains unchanged. Real gate
`wf-gate-d1be49785472` passes all four exact cases with zero failures/errors/skips using
Flowable REST 8.0.0, Java 21, locked ARM development images and PostgreSQL. The existing
public REST checks also pass deployment/version isolation, actual engine restart, Human
completion, literal Timer continuation and bounded failure behavior. This ARM artifact
remains explicitly qualification-only; no dependency status was promoted.

New production-factory cases run deploy/start, observed Human task and independently
authorized S5 completion through actual ASGI HTTP and background lifespan. Success and
real-write-then-response-loss cases each retain one deployment/start/completion call;
public historic-process lookup finds exactly one instance, task history is ended and
the completion marker names the original platform command. Rebuilding the app graph
preserves events and produces no repeated effect. Revocation before dispatch yields no
completion call. Business status remains distinct from Workflow completion. This is app
graph restart, not an OS process crash or manual HTTPS/browser acceptance claim.

Independent review found two gate P2s: project-label checks missed an unlabelled exact-name
volume, and pytest selection could omit scenarios. Before final rerun, the gate gained
exact configured-volume and default-network rejection before up, cleared pytest overrides,
and enforced the four exact case names and count. Eleven new guard tests cover collisions,
tool failure and incomplete/duplicate/unknown matrices. The first project's passing cases
(`wf-gate-09ab4bf3a2e0`) remain intermediate evidence; final acceptance uses only the repaired
fresh run. Independent re-review found no remaining confirmed P0/P1/P2.

42 launcher/guard tests pass, as do six-file strict mypy, scoped Ruff and baseline checks.
Final run source hashes match the files tested. Ignored evidence is in
`.local/workflow-gate/wf-gate-d1be49785472/result.json`, its JUnit/log, and root
`workflow-production-live-final-20261010.*` / `workflow-live-guards-final-20261010.*` /
`workflow-live-types-final-20261010.*`. Both owned projects were stopped and retained;
no old volume was deleted, converted or adopted. Original protection hashes remain intact.

Remaining: an explicit operator-owned reader for the manual launcher, full v5/plugin/Calendar
admission, Agent persistent dispatch/unknown reconciliation plus qualified Gateway topology,
and RAGFlow/model execution qualification. None is silently enabled by this checkpoint.
