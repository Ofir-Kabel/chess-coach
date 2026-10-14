# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `start.bat` launcher (starts the server if needed and opens the browser) and an app icon for a desktop shortcut.
- Sync finished games from the chess.com public API into a local SQLite database.
- API: `POST /api/sync`, `GET /api/games`, `GET /api/games/{uuid}`.
- Game review screen: green board, move list with clocks, keyboard navigation (←/→/Home/End/F), flip board.
- Games list with result, opponent and date.
- Stockfish analysis in a background queue: eval bar, best-move arrow, move classification (Great/Best/Excellent/Good/Inaccuracy/Mistake/Miss/Blunder), accuracy per game.
- Deep links to a move: `#/game/<id>/<ply>`.
- Coach explanations per move in plain English (hanging pieces, missed threats, forks, mates, material, opening principles, time pressure), each with the principle behind it. Claims come only from the engine line.
- Board highlights: squares around the king (attacked / blocked / safe) and under-protected pieces (toggle with K).
- Profile page: accuracy and rating trends, accuracy per game phase, errors per game, share of errors under time pressure, recurring weaknesses ranked by cost with practice advice and links to the exact moves, opening scores.
- Per-position time cap for analysis (`ANALYSIS_MAX_SECONDS`, default 1s); engine uses half the CPU cores by default.

## [0.1.0] - 2026-10-14

### Added

- Initial project scaffold (api, bot).
