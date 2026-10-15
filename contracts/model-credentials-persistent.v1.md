# Encrypted model credentials — approved code / separately gated activation

Authority: CR-S6-MODEL-PERSISTENT-KEY-003. This supplement supersedes the default
memory-only/TTL wording only when an explicitly configured encrypted backend is active.
The existing API routes, owner/menu/DENY checks, TEST scope, current revision/generation,
no-store/error redaction and at-most-once execution boundaries remain mandatory.

## Storage and lifecycle

- `storage=encrypted_postgres`, reference `credential://encrypted/<key-id>/<generation>`;
  expiry is null. Missing state also identifies the configured backend. Legacy
  `process_memory` retains its own reference, thirty-minute limit and restart loss.
- AES-256-GCM uses a fresh twelve-byte random nonce, authenticated exact registry,
  revision, generation, owner, provider, model, endpoint, created timestamp and key ID.
  PostgreSQL receives only ciphertext/nonce/metadata. The installation key is separate.
- The encrypted payload includes the Key and bounded idempotency data. A restarted
  process may replay only matching current material and authority. Retired material
  is unavailable; an old receipt does not permit another dispatch or secret recovery.
- Blank same-target editing retains the Key through the existing transaction. Replacement
  writes a new generation and removes prior encrypted material atomically; encryption or
  transaction failure preserves the previous state. Current test qualification is invalidated.
- Explicit owner-authorized revoke retains audit/binding history and removes ciphertext.
  Historical database backups can retain ciphertext. Revocation does not revoke the original
  supplier account Key. There is no list/export/plaintext-read endpoint or browser persistence outside the
  explicitly enabled owner-only exception in `model-key-reveal.v1.md`.
- Independent committed-binding verification precedes use. State/readiness may internally
  authenticate/decrypt material to report availability without returning plaintext or
  dispatching work; only the separately enabled explicit reveal route may return plaintext. Missing/wrong master, altered material or another owner fails closed.

## Configuration, migration and recovery

The local launcher accepts `--credential-master-key-file` only with explicit local-state
mode. It never generates, repairs, chmods or overwrites a key. The absolute resolved path
must be outside this repository, not a symlink; immediate parent is service-owned 0700,
file is a service-owned regular single-link 0400/0600 file. Closed JSON shape:
schema_version `model-master-key/1`, UUID key_id, strict base64 encoding of 32 key bytes.
No key value belongs in this contract, an environment variable, image, source tree or log.

Migration 0072 adds storage mode, nullable expiry only for persistent generations,
encrypted material and deferred completeness constraints. It retains the existing exact
provider ledger guards. It creates no Key, grant, approval, provider policy or call.
Empty isolated fixtures support up/down/up. Once persistent history exists, down refuses;
operational rollback preserves schema/history/material and suspends use pending repair.

Back up ciphertext/database and escrow the exact master separately. Restore requires both;
there is no recovery from a lost master. A historical database restore can rewind revocations,
so reconcile them or rotate supplier Keys before reopening external use. Host/service-account
compromise that obtains both database and master can decrypt Keys. Key rotation and remote KMS
are outside this bounded implementation. Mac ARM is tested; Linux ARM/x86 artifacts are pinned,
but deployment permissions and runtime acceptance still need validation on those hosts.

## Same-form test action

New/dirty configuration and Key input keep the test action available. The first click saves
and reads preflight conditions without sending a model request. After the target, one-call
limit and maximum fee are visible, a distinct explicit click confirms that exact offer.
Missing Key, runtime, tariff, destination, egress or budget returns readable blockers.
There is no auto-retry after a submitted/unknown request; result refresh is read-only.
Explicit Key removal is confirmed in the same form and refreshes current metadata.

This does not add a supplier protocol. Only the existing `deepseek-chat/1` adapter and exact
configured DeepSeek model at `https://api.deepseek.com/chat/completions` can be qualified.
An arbitrary model name, saved Key or passing synthetic test does not prove supplier support.
Other protocols remain unavailable for execution. Real model/tariff/IP/egress/budget admission
and user-triggered real calls are separate from persistence activation.
