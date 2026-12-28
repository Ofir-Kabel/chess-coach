# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Training: 5,412 puzzles in 26 Hebrew courses (endgames, mates, tactics). Puzzles are chosen near a
  training rating that starts from the latest chess.com rating, failed ones come back after 1, 3 and
  7 days, and difficulty and starting piece can be filtered.
- Every training move is explained in Hebrew: what it does, where it leads, why the runner-up is worse,
  and how the opponent punishes a mistake (shown on the board). Solutions can be stepped through.
- Mistake simulation: after a wrong move the board plays the best moves for both sides until the cost is
  clear (mate, a lost piece, or a win that slipped away), with pause, step and replay.
- Mate ladder: the same forced mate, starting one move earlier at each step.
- `python -m chess_coach.import_puzzles` builds an engine-checked library from the CC0 Lichess puzzle
  database. New setting `PUZZLES_PATH`.

### Fixed

- Shutting down no longer logs an error when Stockfish has already exited.

### Fixed

- Default port changed from 8000 to 8910: another local project on this machine also defaults to
  8000, so the desktop shortcut could open that app's page instead of chess-coach. `/health` now also
  reports `"service": "chess-coach"`, and `start.vbs` checks for it before reusing an "already
  running" server, so a future port collision fails over to starting chess-coach instead of silently
  showing the wrong app.

## [0.2.0] - 2026-10-15

First public release.

### Added

- Sync finished games from the chess.com public API into a local SQLite database
  (`POST /api/sync`, `GET /api/games`, `GET /api/games/{uuid}`).
- Game review screen: green board, move list with clocks, eval bar, keyboard navigation
  (arrow keys, Home/End, `F` flip, `E` engine move, `K` highlights, `X` explore), deep links to a move
  (`#/game/<id>/<ply>`).
- Stockfish analysis in a background queue with move classification
  (Great/Best/Excellent/Good/Inaccuracy/Mistake/Miss/Blunder) and accuracy per game.
- Plain-English coaching per move: what went wrong, why the best move is best (what it attacks,
  protects, opens or develops), and the principle behind it. Tactical claims come only from the engine line.
- Board highlights: squares around the king (attacked, blocked, safe), under-protected pieces, and
  "your least active piece" with safer squares for it.
- Explore mode: drag pieces to try your own move from any position; the engine rates it, shows the best
  move and where the line leads (`POST /api/explore/move`, `GET /api/explore/legal`).
- Profile page: accuracy and rating trends, accuracy by game phase, errors per game, share of errors under
  time pressure, recurring weaknesses ranked by cost with practice advice and links to the exact moves,
  opening scores.
- `start.vbs` launcher: starts the server without a console window, opens the app in an Edge app window,
  and stops the server (and Stockfish) shortly after that window is closed; never while an analysis is
  running. Settings `EXIT_ON_CLOSE`, `API_RELOAD`, `ANALYSIS_DEPTH`, `ANALYSIS_MAX_SECONDS`,
  `ENGINE_THREADS`, `STOCKFISH_PATH`.
- `Makefile`, pre-commit hooks, CI, and exact dependency pins.

### Fixed

- A mistyped chess.com username now gives a clear "no user named ..." message instead of an internal server
  error, and permanent client errors (404) are no longer retried.
- The browser always revalidates the front-end files, so an update is never hidden by a stale cache.
- Ratings are hidden instead of showing "(?)" when a game has none.

## [0.1.0] - 2026-10-14

### Added

- Initial project scaffold.
