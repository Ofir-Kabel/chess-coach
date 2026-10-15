# How it works

## Data flow

```
chess.com public API ──► SQLite (games) ──► Stockfish (one entry per position, MultiPV 3)
                                                │
                              review.py: win%, accuracy, move class
                                                │
                              explain.py: plain-English reasons + board marks
                                                │
                              api/app.py ──► browser (static/app.js + chessground)
```

- **Sync** (`chesscom.py`): reads the player's monthly archives. Past months are fetched once; the latest
  month is refreshed every time. Only standard chess is stored.
- **Analysis** (`engine.py`, `analyzer.py`): every position of a game is searched to depth 14 or 1.0 s,
  whichever comes first (`ANALYSIS_DEPTH`, `ANALYSIS_MAX_SECONDS`), with MultiPV 3 and the first 8 plies of
  each line kept. Games are analysed one at a time by a background thread with a single engine process.
  Results are stored in the `analysis` table, so a game is analysed once.
- **Review** (`review.py`) and **explanations** (`explain.py`) are computed from the stored engine output
  whenever a game is opened. Nothing about them is stored, so improving the rules improves old games.

## Scores

- **Win%** from centipawns (clamped to ±1000) uses the lichess formula
  `50 + 50 * (2 / (1 + exp(-0.00368208 * cp)) - 1)`; a forced mate counts as 100% or 0%.
- **Move accuracy** = `103.1668 * exp(-0.04354 * drop) - 3.1669`, clamped to 0..100, where `drop` is the
  win% the mover lost.
- **Game accuracy** = average of the arithmetic and the harmonic mean of the move accuracies, so a few
  blunders pull it down.

These are the published lichess formulas. chess.com's Game Review formula is not public, so numbers are
close to, but not identical with, chess.com's.

## Move classes

| Class | Rule |
|---|---|
| Best | the engine's top move |
| Great | best move that is a quiet "only move": not a capture or check evasion, at least 20 win% better than the second line, and the position stays at 30% or more after it |
| Excellent / Good | win% drop under 2 / under 5 |
| Inaccuracy | drop under 10 |
| Mistake | drop under 20 |
| Blunder | drop of 20 or more |
| Miss | a mistake or blunder played right after the opponent's mistake or blunder, while still at 30% or more |

## Explanations

Every sentence is one of two kinds:

1. **Engine-confirmed tactics.** "Allows checkmate in 3", "wins a rook's worth of material", forks and
   missed captures are only claimed when the engine's own line shows them (material is measured at a quiet
   point within 6 plies, so a fair trade is not reported as a loss).
2. **Board facts** read directly off the position: a piece attacked and undefended, how many squares a piece
   controls before and after a move, a pawn move that frees a bishop, development and castling, central
   squares.

The "least active piece" tip looks at your knights, bishops and rooks (rooks are skipped in the opening) and
flags one that controls at most 3 (knight), 4 (bishop) or 4 (rook) squares. The suggested squares are safe
ones where it would control at least 2 more. A time-pressure note appears when under
`max(30 s, 10% of the starting time)` was left.

## Explore mode

Dragging a piece sends the position and move to `POST /api/explore/move`. The server checks the move is
legal, analyses the position before and after (depth 14, up to 2 s each, cached by position) with a separate
engine process and returns the same review fields as a game move, plus where the engine expects the game to
go. Scores can differ by a few hundredths from the stored analysis because the search is time limited.

## Profile

Each of your mistakes is tagged with one primary habit (for example "missed free material" or "left a piece
hanging"). Habits are ranked by the total win% they cost you, with practice advice and links to the exact
moves.

## Window lifecycle (`start.vbs`)

The page sends a heartbeat every 5 s and a "closing" signal when it is closed. A server started by the
launcher stops 15 s after "closing" unless a new heartbeat arrives (a reload), after 120 s without any
heartbeat, or after 120 s if no page ever connected. It never stops while an analysis is queued or running.

## Limitations

- Explanations are rule based, not a language model. They cover tactics and basic positional ideas; deeper
  strategic themes (pawn structure plans, prophylaxis) are not explained yet.
- Analysis is time limited, so evaluations of the same position can vary slightly between runs.
- Accuracy is not chess.com's number.
- Only tested on Windows 11. Engine integration tests are skipped in CI because Stockfish is not installed
  there.
