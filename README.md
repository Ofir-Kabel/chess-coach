# chess-coach

A local chess coach that reviews your chess.com games with Stockfish and explains each mistake in plain English.

[![CI](https://github.com/Ofir-Kabel/chess-coach/actions/workflows/ci.yml/badge.svg)](https://github.com/Ofir-Kabel/chess-coach/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Ofir-Kabel/chess-coach)](https://github.com/Ofir-Kabel/chess-coach/releases)

[How it works](docs/how-it-works.md) · [Changelog](CHANGELOG.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

![Game review: the coach explains why 9...b5 is a mistake, marks the best move with a green arrow and lists why it is best](docs/images/review.png)

*Screenshot uses a public-domain historical game (Morphy, 1858), not real account data.*

Engines tell you the best move but not why. chess-coach downloads your finished games from chess.com,
analyses every position with Stockfish, and for each move tells you what went wrong, what the best move
was and why it is best, and which general principle you missed. Everything runs on your own computer.

**Status:** v0.2.0, first public release. Works end to end; tested on Windows 11 only (see
[Tested on](#tested-on)).

## Quick start

Windows (PowerShell), Python 3.14+ and Git installed:

```powershell
git clone https://github.com/Ofir-Kabel/chess-coach.git
cd chess-coach
python -m venv .venv
.venv\Scripts\python -m pip install -e .
Copy-Item .env.example .env          # then set CHESSCOM_USERNAME=<your chess.com username> in .env

# Stockfish (free): download the official build into engine\
New-Item -ItemType Directory -Force engine | Out-Null
Invoke-WebRequest https://github.com/official-stockfish/Stockfish/releases/download/sf_19/stockfish-windows-x86-64-universal.zip -OutFile engine\stockfish.zip
Expand-Archive engine\stockfish.zip engine\sf
Move-Item engine\sf\stockfish\stockfish-windows-x86-64-universal.exe engine\stockfish.exe

.venv\Scripts\python -m chess_coach.api
```

Open <http://127.0.0.1:8910>, click **Sync games**, open a game and click **Analyze this game**
(about 1-2 minutes per game on the test machine). Stop the server with Ctrl+C.

Windows users can also double-click `start.vbs`: it starts the server without a console window, opens an app
window, and stops everything again shortly after you close that window.

## What it looks like

![Explore mode: a move dragged on the board is rated, compared with the best move and the engine's expected reply is drawn in red](docs/images/explore.png)

*Explore mode: drag a piece to try your own move and see where it leads.*

![Profile page: accuracy trend, accuracy by phase and the recurring weaknesses ranked by how much they cost](docs/images/profile.png)

*Profile page, built from three demo games.*

## Features

- Pulls your finished games from the public chess.com API (username only, no password).
- Stockfish review of every move: eval bar, best-move arrow, and a class for each move (Great, Best,
  Excellent, Good, Inaccuracy, Mistake, Miss, Blunder) plus accuracy per game.
- Plain-English coaching: what the move allowed, why the best move is best (what it attacks, protects,
  opens or develops), and the general principle behind it.
- Board highlights: squares around the king (attacked, blocked, safe), under-protected pieces, and your
  least active piece with safer squares for it.
- **Explore mode:** drag pieces to try your own move from any position; the engine rates it and shows where
  it leads.
- **Training:** 5,412 engine-checked puzzles in 26 courses (endgames, mates, tactics), explained move by
  move in Hebrew. A wrong move is played out on the board until you see what it cost. The app picks
  puzzles near your level and repeats the ones you failed. For a larger library, download `lichess_db_puzzle.csv.zst` from
  [database.lichess.org](https://database.lichess.org/#puzzles) and run
  `python -m chess_coach.import_puzzles lichess_db_puzzle.csv.zst --scale 3`.
- **Profile:** accuracy and rating trends, accuracy by game phase, your recurring weaknesses ranked by how much
  winning chance they cost, with practice advice and links to the exact moves.

## Requirements

- Python 3.14 or newer, Git
- [Stockfish](https://github.com/official-stockfish/Stockfish/releases) (free; the quick start downloads
  version 19)
- A chess.com username (public profile). No account login or API key.
- Any recent PC. Analysis speed scales with CPU cores.

## Tested on

- Windows 11, Python 3.14.8, Stockfish 19 (`stockfish-windows-x86-64-universal`), Microsoft Edge.
- CI (Ubuntu, Python 3.14): formatting, lint and the unit tests. Engine integration tests are skipped there
  because Stockfish is not installed on the runner.
- **Not verified:** running the app on macOS or Linux. It should work with a Stockfish binary for that
  system (set `STOCKFISH_PATH`), but this has not been tried.

## Usage

| Key | Action |
|---|---|
| `←` `→` | previous / next move (in explore mode `←` takes a move back) |
| `Home` `End` | first / last move |
| `F` | flip the board |
| `E` | also show the best move in the current position |
| `K` | toggle king-square, hanging-piece and least-active-piece highlights |
| `X` | start / leave explore mode (`Esc` also leaves) |

Settings live in `.env` (see `.env.example`):

| Setting | Default | Meaning |
|---|---|---|
| `CHESSCOM_USERNAME` | none | whose games to sync |
| `STOCKFISH_PATH` | `engine/stockfish.exe` | engine binary |
| `ANALYSIS_DEPTH` | 14 | search depth per position |
| `ANALYSIS_MAX_SECONDS` | 1.0 | time cap per position (depth or time, whichever first) |
| `ENGINE_THREADS` | half the CPU cores | threads for the background analysis |
| `DB_PATH` | `data/chess_coach.db` | local SQLite file |
| `API_HOST` / `API_PORT` | `127.0.0.1` / `8910` | where the server listens |

The app only talks to the public chess.com API. There is no telemetry; your games and analysis stay in the
local database file.

## When not to use it

- You want exactly chess.com's numbers: accuracy uses the published lichess formula, so it is close to, but
  not the same as, chess.com's Game Review.
- You need deep strategic explanations (pawn-structure plans, prophylaxis). The explanations are rule based
  and cover tactics and basic positional ideas. See [limitations](docs/how-it-works.md#limitations).
- You need other platforms: only chess.com is supported.

## Troubleshooting

- **"Stockfish not found"**: put the binary at `engine\stockfish.exe` or set `STOCKFISH_PATH` in `.env`.
- **"CHESSCOM_USERNAME is not set"**: add it to `.env` and restart the server.
- **"chess.com has no user named ..."**: check the spelling of `CHESSCOM_USERNAME`.
- **Port 8910 is busy**: set `API_PORT` in `.env`.
- **`start.vbs` shows an error**: details are in `logs\server.log`.

## Development

```bash
python -m pip install -r requirements-dev.txt
make test      # pytest
make lint      # ruff format --check + ruff check
make format
```

`make` is optional on Windows; the underlying commands are in [AGENTS.md](AGENTS.md). See
[CONTRIBUTING.md](CONTRIBUTING.md) for the branch and commit conventions.

## License and credits

No license has been chosen yet, so all rights are reserved by default. The app uses GPL-3.0 libraries
(python-chess, chessground) and Stockfish; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Author: [@Ofir-Kabel](https://github.com/Ofir-Kabel).
