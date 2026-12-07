# Contributing & GitHub SDLC Workflow

This repository follows the **Antigravity + GitHub SDLC** workflow. Every code change must map to a vertical slice, pass local verification, and merge via Pull Request.

## 1. Branching Strategy

| Branch | Purpose | Protection / Merge Rule |
| --- | --- | --- |
| `main` | Production / stable releases | Protected. Merge only from `develop` (Release PR) or `hotfix/*`. Tag with SemVer (`vX.Y.Z`). |
| `develop` | Integration branch for slices | Protected. Receives feature/fix PRs via **Squash and Merge**. |
| `feat/<issue-id>-<short-slug>` | New vertical slice or feature | Branch from `develop`; delete after merge. |
| `fix/<issue-id>-<short-slug>` | Non-production bug fix | Branch from `develop`; delete after merge. |
| `hotfix/<short-slug>` | Urgent production fix | Branch from `main`; merge back into **both** `main` and `develop`. |

## 2. Conventional Commits

Every commit message must follow [Conventional Commits](https://www.conventionalcommits.org/):

```text
<type>(<optional-scope>): <imperative summary>
```

Allowed types:
- `feat`: New vertical slice or user-facing capability
- `fix`: Bug fix
- `docs`: Documentation (`SRS.md`, `SDD.md`, `AGENTS.md`, `README.md`)
- `refactor`: Code restructuring without behavior change
- `test`: Adding or updating tests
- `chore`: Tooling, dependencies, CI, or repo maintenance

Rules:
- Keep commits **atomic and verified** (lint + typecheck + tests passing).
- Never commit `.env` or real credentials.
- Never start a second large AI refactor on a dirty working tree; commit or stash first.

## 3. Antigravity Implementation Loop

1. Create or pick one GitHub Issue for a single vertical slice.
2. Branch off `develop`: `git checkout develop && git checkout -b feat/<id>-<slug>`.
3. Prompt Antigravity with **only** the relevant section of `SDD.md` and target files.
4. Run local verification before staging:
   - `ruff check .`
   - `ruff format --check .`
   - `mypy src`
   - `pytest`
5. Ask Antigravity to self-review `git diff` against `SRS.md`, security rules, and edge cases.
6. Push branch and open a PR targeting `develop` with `Closes #<id>`.
7. Start a **fresh Antigravity session** for the next vertical slice to prevent context drift.

## 4. Release & Hotfix Protocol

- **Release Promotion**: When a milestone is verified on `develop`, open a Release PR `develop -> main`. After merge:
  ```bash
  git checkout main && git pull
  git tag -a v0.1.0 -m "Phase 1 MVP release"
  git push origin v0.1.0
  ```
- **Hotfix**: Branch `hotfix/<slug>` from `main`, patch and verify, open PRs into both `main` and `develop`, then tag `vX.Y.(Z+1)`.
