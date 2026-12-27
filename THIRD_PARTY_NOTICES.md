# Third-party notices

## Included in this repository

| Component | Where | Author | License |
|---|---|---|---|
| [chessground](https://github.com/lichess-org/chessground) 9.2.1 | `src/chess_coach/static/vendor/chessground.min.js`, `chessground.base.css` | Lichess contributors | GPL-3.0-or-later |
| "cburnett" chess piece set (embedded in `chessground.cburnett.css`) | `src/chess_coach/static/vendor/chessground.cburnett.css` | [Colin M.L. Burnett](https://en.wikipedia.org/wiki/User:Cburnett) | GPLv2+ (as listed in [lichess-org/lila COPYING.md](https://github.com/lichess-org/lila/blob/master/COPYING.md)) |
| [Lichess puzzle database](https://database.lichess.org/#puzzles) (selection) | `src/chess_coach/library.json` | Lichess | CC0 1.0 |

The puzzles come from the sample in [jupiutrera/open-chess](https://github.com/jupiutrera/open-chess)
(commit `6a5b0d7`) and were re-checked with Stockfish.

The chessground files are unmodified copies from the npm package `chessground@9.2.1` and keep their own licenses.

## Used at runtime, not included

| Component | Version | License |
|---|---|---|
| [python-chess](https://github.com/niklasf/python-chess) | 1.11.2 | GPL-3.0-or-later |
| [Stockfish](https://github.com/official-stockfish/Stockfish) (downloaded by the user into `engine/`) | 19 | GPL-3.0 |
| FastAPI | 0.143.1 | MIT |
| Uvicorn | 0.54.0 | BSD-3-Clause |
| HTTPX | 0.28.1 | BSD-3-Clause |
| Tenacity | 9.2.1 | Apache-2.0 |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| Pydantic | 2.14.1 | MIT |

License names were read from each package's metadata at the pinned versions.

## Demo games in the screenshots

The screenshots in `docs/images/` use public-domain historical games (Morphy, 1858; Anderssen, 1851 and
1852). They contain no data from real chess.com accounts.

## This project's own license

No license has been chosen yet, so by default all rights are reserved. Because the app uses GPL-3.0
libraries, GPL-3.0-or-later would be the consistent choice if a license is added.
