# AGENTS.md

chess-coach is a local web app that downloads your chess.com games, reviews them with Stockfish and
explains each mistake in plain English. Python 3.14, FastAPI, SQLite, vanilla JS front end.

## Layout

| Path | Purpose |
|---|---|
| `src/chess_coach/chesscom.py` | chess.com public API sync (archives, game parsing) |
| `src/chess_coach/db.py` | SQLite storage (games, analysis, archives) |
| `src/chess_coach/pgn.py` | PGN to a flat list of positions |
| `src/chess_coach/engine.py` | Stockfish calls, one entry per position |
| `src/chess_coach/analyzer.py` | background queue, one engine process |
| `src/chess_coach/review.py` | win%, accuracy, move classification |
| `src/chess_coach/explain.py` | plain-English reasons, weakest piece, board marks |
| `src/chess_coach/explore.py` | "try another move" mode (on-demand analysis) |
| `src/chess_coach/training.py` | training puzzles and move verdicts (`puzzles.json`) |
| `src/chess_coach/import_puzzles.py` | Lichess puzzle database importer |
| `src/chess_coach/profile.py` | cross-game weaknesses and trends |
| `src/chess_coach/lifecycle.py` | stops a launcher-started server when its window closes |
| `src/chess_coach/api/app.py` | HTTP endpoints, serves `static/` |
| `src/chess_coach/static/` | front end; `vendor/` is third-party, never edit |
| `tests/` | one test file per module |

## Commands

```bash
make setup     # venv + pinned dependencies
make run       # http://127.0.0.1:8910
make test      # pytest
make lint      # ruff format --check + ruff check
make format    # ruff format + ruff check --fix
```

Windows without `make`: `.venv\Scripts\python -m pytest`, `.venv\Scripts\python -m ruff check .`,
`.venv\Scripts\python -m chess_coach.api`.

## Rules

- Read the files you change first and follow the existing patterns, naming and comment density.
- Settings only through `src/chess_coach/config.py`. No `os.getenv` elsewhere. A new setting also goes
  in `.env.example`.
- Dependencies are pinned exactly in `requirements.txt` / `requirements-dev.txt`. Do not add one
  without approval.
- `explain.py` may state a tactical claim ("wins a knight", "allows mate") only when the engine line
  shows it. Everything else must be a fact read off the board.
- Errors fail loudly with a message that says what failed and why. No silent fallbacks.
- User-visible changes get a line under `[Unreleased]` in `CHANGELOG.md`.
- One branch per change (`feat/`, `fix/`, `docs/`, `chore/`), Conventional Commits.

## Forbidden

- Editing `src/chess_coach/static/vendor/` (third-party, see `THIRD_PARTY_NOTICES.md`).
- Committing `.env`, `data/`, `engine/`, `logs/` or any real game data. Screenshots and examples use
  public historical games only.
- Committing or pushing without the owner's approval.

## Common agent mistakes

- Opening a `SimpleEngine` in a test or script and not calling `quit()`/`close()`: the process then hangs at
  exit. Always close engines (`Explorer.close()`).
- Inventing a rating/accuracy number: accuracy uses the lichess formula and differs slightly from
  chess.com's.
- Forgetting that engine tests are skipped when `engine/stockfish.exe` is missing, so CI does not run them.

## Definition of done

`make lint` and `make test` pass, `CHANGELOG.md` is updated, and every command in `README.md` still works.
