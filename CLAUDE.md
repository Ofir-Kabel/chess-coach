# chess-coach

Local chess coach that analyzes your chess.com games with Stockfish and explains mistakes.

Profiles: api, bot. Full conventions: [docs/METHODOLOGY.md](docs/METHODOLOGY.md).

## Commands

- Activate venv: `.venv\Scripts\Activate.ps1` (Windows) or `source .venv/bin/activate`
- Install: `python -m pip install -r requirements-dev.txt`
- Format: `ruff format .`
- Lint: `ruff check .`
- Test: `pytest`
- Run API: `python -m chess_coach.api`

## Rules

- Code lives in `src/chess_coach/`. Tests live in `tests/`, one test file per module.
- Settings come only from `src/chess_coach/config.py`. No `os.getenv` anywhere else.
- Secrets live in `.env` (gitignored). Every new variable also goes in `.env.example`.
- Runtime deps go in `requirements.txt`, dev tools in `requirements-dev.txt`.
- Git: one branch per change (`feat/...`, `fix/...`), Conventional Commits.
  No direct commits to `main` after the initial commit.
- Before every commit, `ruff format .`, `ruff check .` and `pytest` must pass.
- User-visible changes get a line in `CHANGELOG.md` under `[Unreleased]`.
