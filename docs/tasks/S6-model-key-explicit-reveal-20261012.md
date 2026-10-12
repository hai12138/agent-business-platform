# S6 saved model Key display and connection-result repair

Status: implementation and synthetic validation in the isolated `codex/deepseek-connection-20261012` checkout; no live deployment.
Authority: CR-S6-MODEL-REVEAL-001, Human's saved-Key display and reopen clarification, and reported connection-test UI defects. The Human wants full saved Key text fetched on every editor open; close must not revoke it. Work remains on synthetic Keys only. Live API/Web switching requires separate approval.

Scope: owner-only guarded reveal in the existing model editor; blank replacement input; current test ID read-only result polling; stale-success invalidation on dirty input; no duplicate confirm, no unknown retry. Existing distinct target/fee confirmation remains. Current root checkout's protected dirty files and actual model credentials are out of scope. No Provider call, database migration, grant, dependency, navigation/menu change or live service operation.

Validation: 298 focused synthetic API tests; all 1,875 Web tests in 130 files; Web ESLint, TypeScript and Vite build; changed Python Ruff and strict mypy; baseline validator; and the synthetic HTTPS browser fixture all pass. The fixture covers save, automatic reveal on reopening, dirty-input hiding, one explicit connection-test confirmation, automatic result reading, unknown without retry, and late-response isolation on close/session change. No test reads a real Key or calls a Provider.

Live limitation: the running API has no reload and the running Web serves the root checkout, so this isolated source has not been activated. The current local API launcher does not pass the default-off reveal flag; its source-head assertion also needs updating for this checkpoint before a separately approved restart. Actual Key rendering remains for the Human to verify after that approval. A diagnostic `unknown` remains a reserved uncertain call; generic existing code does not prove whether a socket write occurred.
