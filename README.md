# chess-coach

Local chess coach that analyzes your chess.com games with Stockfish and explains mistakes.

## Requirements

- Python 3.14+
- Git

## Setup

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cp .env.example .env
```

Then set `CHESSCOM_USERNAME` in `.env` (username only, no password: the chess.com API is public).

### Stockfish

Download the official free build from
https://github.com/official-stockfish/Stockfish/releases (Windows: `stockfish-windows-x86-64-universal.zip`),
unzip it, and save the exe as `engine/stockfish.exe` (gitignored).
Or point `STOCKFISH_PATH` in `.env` at an existing binary.

## Usage

```powershell
python -m chess_coach.api
```

Open http://127.0.0.1:8000 and:

1. **Sync games** pulls your finished games from chess.com.
2. **Review** a game, then **Analyze this game** (about 1 minute at depth 14).
3. Step through moves with ← / →. Each move shows its classification, the best move (green arrow),
   a plain-English explanation and the principle behind it.
   The best move is always marked and explained, and your least active piece is highlighted with
   better squares for it. `E` shows the best move in the current position, `K` toggles the
   highlights (king squares, hanging pieces, least active piece), `F` flips the board.
   `X` (or the pawn button) starts **explore mode**: drag pieces to play your own moves from the
   current position and see how they compare with the best move and where they lead
   (`Esc` returns to the game).
4. **Profile** ranks your recurring weaknesses, with practice advice and links to the exact moves.
   Use **Analyze 20 more games** to grow the sample.

Accuracy and win% use the published lichess formulas, so numbers are close to chess.com's
Game Review but not identical.

## Development

```bash
ruff format .   # format
ruff check .    # lint
pytest          # test
```

Git workflow: [CONTRIBUTING.md](CONTRIBUTING.md). Conventions: [docs/METHODOLOGY.md](docs/METHODOLOGY.md).

## Project layout

```
chess-coach/
├── docs/
│   └── METHODOLOGY.md
├── src/
│   └── chess_coach/
│       ├── api/
│       │   ├── __init__.py
│       │   ├── __main__.py
│       │   └── app.py
│       ├── bot/
│       │   ├── __init__.py
│       │   └── client.py
│       ├── __init__.py
│       ├── __main__.py
│       ├── config.py
│       └── main.py
├── tests/
│   ├── __init__.py
│   ├── test_api.py
│   ├── test_bot.py
│   └── test_smoke.py
├── .editorconfig
├── .env.example
├── .gitattributes
├── .gitignore
├── CHANGELOG.md
├── CLAUDE.md
├── CONTRIBUTING.md
├── README.md
├── pyproject.toml
├── requirements-dev.txt
└── requirements.txt
```
