# S0-00B2 — Local bootstrap and first push

## Goal

Create a minimal public engineering-governance baseline in a new local Git repository and publish it as the first `main` commit to the existing empty public repository.

## Authorized scope

- Create the approved project directory and required documentation subdirectories.
- Initialize Git with `main` as the initial branch.
- Configure the user-approved commit identity only in this repository.
- Create only the seven approved baseline files.
- Add the approved GitHub repository as `origin` without embedding credentials.
- Review the exact staged files and diff, create one initial commit, push `main`, and compare local and remote commit IDs.

## Approved files

- `README.md`
- `AGENTS.md`
- `.gitignore`
- `.gitattributes`
- `.editorconfig`
- `docs/PROJECT_STATUS.md`
- `docs/tasks/S0-00B2-bootstrap.md`

## Checks

- Confirm the target path is new, is not redirected, and is not inside another Git repository.
- Confirm the remote owner and repository name, anonymous public readability, and absence of branches or commits.
- Stage files by explicit path and verify the staged file list and complete staged diff.
- Scan staged text for credentials, private email addresses, internal addresses, machine-specific details, and unapproved material.
- Verify ignore behavior for representative local, environment, dependency, build, log, runtime, backup, key, and model-weight paths while ensuring `.env.example` and SQL migrations remain trackable.
- Verify the repository-level commit identity, `origin`, local and remote commit IDs, and final worktree state.

## Known boundaries

- This task does not install dependencies, run a framework scaffold, build or test a product, operate containers, modify system settings, diagnose browser automation, or implement business features.
- No license is selected and no GitHub Actions, Pages, Release, or deployment configuration is created.
- At preparation time, the push result is not yet known. The final outcome and commit SHA are reported in the S0-00B2 conversation result without rewriting this commit.
