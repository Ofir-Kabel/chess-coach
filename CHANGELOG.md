# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning: [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Sync finished games from the chess.com public API into a local SQLite database.
- API: `POST /api/sync`, `GET /api/games`, `GET /api/games/{uuid}`.
- Game review screen: green board, move list with clocks, keyboard navigation (←/→/Home/End/F), flip board.
- Games list with result, opponent and date.

## [0.1.0] - 2026-10-14

### Added

- Initial project scaffold (api, bot).
