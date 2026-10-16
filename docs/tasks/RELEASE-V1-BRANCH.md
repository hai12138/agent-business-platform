# RELEASE-V1-BRANCH — single line for the final V1 release

Status: **ACTIVE 2026-10-16.** `release/v1` exists and is the only integration line for V1.
It does **not** yet meet the release conditions in `docs/baseline/V1_DOD.md`. Its existence is
not a release, an acceptance claim or permission to push.

## Composition

| Step | Commit | Content |
| --- | --- | --- |
| Base | `2121fe3` (`codex/analyst-autonomy-20261016`) | Running local code: DeepSeek/DSH line `247a50f`, real Agent intent `1720029` (0073), Analyst autonomy A1–A4b (0074) |
| Merge | `bcdd68e` | `codex/backend-closure-20261015` @ `0865ed4`: closure records, launcher workflow/capability flags, 0060/0068 takeovers, BPMN layout fix `b7bddfd`, handoff and CR-002 documents |

### Merge resolution

- **Key reveal (decision D1).** All 21 files of `cc3a854` (a second, default-off saved Key
  reveal) keep the running line's implementation (`a8971ba` / `1b16110` / `c4106df`).
  `cc3a854` is not adopted. No other closure commit touched those files.
- **`tools/local_acceptance/api.py`.** Both sides are kept: reveal/DSH flags, plus the workflow
  engine and capability runtime flags.
- **`docs/PROJECT_STATUS.md`.** Keeps the dated records and the reconciled closure structure.
- **Migrations.** 0058–0065 and 0068–0074, with no duplicate numbers. 0066/0067 stay reserved
  for S7.

### Not yet included (decision D2, card T0.1)

Side branches with commits not in `release/v1`:

| Branch | Unapplied commits |
| --- | --- |
| `codex/security-live-20261010` | 2 |
| `codex/business-agent-test-ui-20261010` | 5 |
| `codex/real-dashboard-20261009` | 2 |
| `codex/branded-login-theme-20261009` | 1 |
| `codex/model-form-usability-20261009` | 1 |
| `codex/real-model-form-20261009` | 1 |
| `codex/real-requirements-20261009` | 1 |
| `codex/reveal-ingress-runtime-20261013` | 1 |

They may be superseded. Each needs a recorded keep/drop decision before any cherry-pick.

**Decision D2 (2026-10-16, Human owner)** after
[`SIDE-BRANCH-INVENTORY-20261016`](SIDE-BRANCH-INVENTORY-20261016.md):
- the 7 superseded commits need no action;
- the 7 open commits are **not merged** (S7 release governance `ec3ff0f`, `f5f21cd`,
  `675d9cb`, `6865317`, `045eb37`; security metadata `7ee15ef`, `6b27386`).

Their branches stay as reference only. S7 is designed and approved afresh in work package P4,
and the release line's `S7-release-channel-design-20261010.md` stays `PROPOSED` until then.

## Validation at `bcdd68e`

- **Web:** `eslint . --max-warnings 0`, `tsc --noEmit`, `vite build` pass; Vitest 136 files /
  2123 tests pass.
- **Python unit run:** `pytest -m "not integration" apps/api/tests tests tools`, without
  `S1_TEST_DATABASE_URL`. 2668 passed, 26 skipped, 87 errors, 5 failures. The 87 errors and
  5 failures are the identical test set on `codex/analyst-autonomy-20261016`:
  - tests that need a test database or DSH artifacts;
  - `tests/test_offline_bundle_check.py`, `tests/test_s0_guardrails.py` and
    `tools/test_arm64_dev_config.py`.
- **ruff:** 9 findings, all present on one of the parent lines. None introduced by the merge.
- **mypy:** 53 errors in 17 files, identical to the autonomy line.
- **Not run:** database integration suites, Flowable smoke, browser anti-drift (F9), visual
  checks. Record these honestly in any later claim.

## Branch rules

1. **New work.** Branch from `release/v1` as `codex/<task>-<date>`, in a new worktree under
   `.local/worktrees/`.
2. **Merging back.** Only after the task's validation passes and the Human owner says to merge:
   `git switch release/v1 && git merge --no-ff codex/<task>-<date>`.
   - No rebase, squash, force, reset or push.
3. **Old branches.** `main` and the older `codex/*` branches stay untouched. Do not delete them.
   `main` moves to `release/v1` only by an explicit Human release decision.
4. **One merge at a time.** Rerun the Web suite and the Python unit run after each merge into
   `release/v1`.
5. **`node_modules` symlink.** A worktree may symlink `apps/web/node_modules` from a worktree
   with an identical `pnpm-lock.yaml`. The symlink appears as an untracked file; never stage it.
