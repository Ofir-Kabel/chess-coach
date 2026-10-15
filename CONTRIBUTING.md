# Contributing

## Setup

See [README.md](README.md#setup).

## Branches

- `main` is always green: tests pass, code is formatted.
- Every change gets its own branch from `main`:
  `feat/<topic>`, `fix/<topic>`, `docs/<topic>`, `refactor/<topic>`, `test/<topic>`, `chore/<topic>`.

## Workflow

```bash
git switch main
git pull                       # skip if there is no remote yet
git switch -c feat/short-topic
# work, commit in small steps
make format                    # or: ruff format . && ruff check --fix .
make lint
make test
git push -u origin feat/short-topic
# open a Pull Request on GitHub, wait for CI, squash-merge
git switch main
git pull
git branch -d feat/short-topic
```

## Commit messages

[Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<optional scope>): <imperative summary, max 72 chars>

<optional body: why, not what>
```

Types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `perf`, `ci`, `build`.

Examples:

```
feat(api): add /users endpoint
fix: handle empty CSV files in loader
chore: bump fastapi to 0.120
```

## Dependencies

- Dependencies are pinned to exact versions. Runtime: `requirements.txt`. Development-only:
  `requirements-dev.txt`. Then run `python -m pip install -r requirements-dev.txt`.
- Third-party code that is copied into the repo must be listed in `THIRD_PARTY_NOTICES.md`.

## Settings and secrets

- Real values go in `.env`. It is gitignored. Never commit it.
- Every new variable also goes in `.env.example` with a placeholder value.
- Read settings only through `src/chess_coach/config.py`.

## Releases

1. Bump `__version__` in `src/chess_coach/__init__.py` ([SemVer](https://semver.org/)).
2. Move the `[Unreleased]` entries in `CHANGELOG.md` under the new version and date.
3. Commit: `chore: release vX.Y.Z`.
4. Tag and push: `git tag vX.Y.Z` then `git push origin main --tags`.
