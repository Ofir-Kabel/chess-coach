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

Then edit `.env` with real values.

## Usage

```bash
python -m chess_coach
```

API server (docs at http://127.0.0.1:8000/docs):

```bash
python -m chess_coach.api
```

Bot / automation: set `API_KEY` in `.env`, then use `chess_coach.bot.client.make_client()`.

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
