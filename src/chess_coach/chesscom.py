"""Fetch a player's finished games from the chess.com public API (no login needed)."""

import logging

import httpx

from . import db
from .bot.client import get_json
from .config import settings

log = logging.getLogger(__name__)

BASE_URL = "https://api.chess.com/pub/player"
USER_AGENT = "chess-coach (local personal app)"

DRAW_RESULTS = {
    "agreed",
    "repetition",
    "stalemate",
    "insufficient",
    "50move",
    "timevsinsufficient",
}


def make_client() -> httpx.Client:
    return httpx.Client(timeout=settings.http_timeout, headers={"User-Agent": USER_AGENT})


def outcome(result: str) -> str:
    """Map a chess.com per-player result code to win / draw / loss."""
    if result == "win":
        return "win"
    if result in DRAW_RESULTS:
        return "draw"
    return "loss"


def archive_urls(client: httpx.Client, username: str) -> list[str]:
    data = get_json(client, f"{BASE_URL}/{username.lower()}/games/archives")
    return data["archives"]


def archive_games(client: httpx.Client, url: str) -> list[dict]:
    return get_json(client, url)["games"]


def sync_games(conn, client: httpx.Client, username: str, now: int) -> int:
    """Download new games. Past months are fetched once; the latest month is always refreshed."""
    urls = archive_urls(client, username)
    done = db.fetched_archives(conn)
    added = 0
    for i, url in enumerate(urls):
        is_latest = i == len(urls) - 1
        if url in done and not is_latest:
            continue
        rows = [g for g in (parse_game(r, username) for r in archive_games(client, url)) if g]
        added += db.upsert_games(conn, rows)
        db.mark_archive(conn, url, now)
        log.info("Archive %s: %d games", url.rsplit("/games/", 1)[-1], len(rows))
    return added


def parse_game(raw: dict, username: str) -> dict | None:
    """Turn a raw chess.com game into a flat row. Returns None for non-standard chess."""
    if raw.get("rules") != "chess" or not raw.get("pgn"):
        return None
    white, black = raw["white"], raw["black"]
    if white["username"].lower() == username.lower():
        my_color, me, opp = "white", white, black
    elif black["username"].lower() == username.lower():
        my_color, me, opp = "black", black, white
    else:
        raise ValueError(f"Game {raw.get('url')} does not include player {username}")
    return {
        "uuid": raw["uuid"],
        "url": raw["url"],
        "pgn": raw["pgn"],
        "end_time": raw["end_time"],
        "time_class": raw.get("time_class", ""),
        "time_control": raw.get("time_control", ""),
        "rated": int(bool(raw.get("rated"))),
        "my_color": my_color,
        "my_rating": me.get("rating"),
        "opponent": opp["username"],
        "opponent_rating": opp.get("rating"),
        "result_code": me["result"],
        "outcome": outcome(me["result"]),
        "eco_url": raw.get("eco", ""),
    }
