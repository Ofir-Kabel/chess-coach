"""HTTP API."""

import sqlite3
import time
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .. import __version__, chesscom, db, engine, explain, explore, pgn, profile, review, training
from ..analyzer import Analyzer
from ..config import settings
from ..explore import Explorer
from ..lifecycle import Lifecycle

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    for cached in (get_explorer, get_trainer):  # close only the engines that were used
        if cached.cache_info().currsize:
            cached().close()


app = FastAPI(title="chess-coach", version=__version__, lifespan=lifespan)


@app.middleware("http")
async def no_cache_api(request: Request, call_next):
    """API data changes as analyses finish, and the front end changes between versions: never let
    the browser reuse a response without asking the server first."""
    response = await call_next(request)
    path = request.url.path
    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    elif path == "/" or path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"  # revalidate; unchanged files are a 304
    return response


@lru_cache
def get_conn() -> sqlite3.Connection:
    return db.connect(settings.db_path)


Conn = Annotated[sqlite3.Connection, Depends(get_conn)]


@lru_cache
def get_analyzer() -> Analyzer:
    return Analyzer(
        get_conn(),
        lambda: engine.open_engine(settings.stockfish_path, settings.engine_threads),
        settings.analysis_depth,
        settings.analysis_max_seconds,
    )


Az = Annotated[Analyzer, Depends(get_analyzer)]


def analysis_running() -> bool:
    if not get_analyzer.cache_info().currsize:
        return False
    overview = get_analyzer().overview()
    return bool(overview["queued"] or overview["running"])


lifecycle = Lifecycle(busy=analysis_running)


@lru_cache
def get_explorer() -> Explorer:
    return Explorer(
        lambda: engine.open_engine(settings.stockfish_path, 2),
        settings.analysis_depth,
        settings.analysis_max_seconds * 2,
    )


Ex = Annotated[Explorer, Depends(get_explorer)]


@lru_cache
def get_trainer() -> Explorer:
    # deeper than explore mode: long mates and pawn breakthroughs need it
    return Explorer(
        lambda: engine.open_engine(settings.stockfish_path, settings.engine_threads),
        training.DEPTH,
        training.MAX_SECONDS,
    )


Tr = Annotated[Explorer, Depends(get_trainer)]


class TrainingMove(BaseModel):
    id: str
    fen: str
    uci: str
    done: int = 0  # correct moves the player has already made in this puzzle


class ExploreMove(BaseModel):
    fen: str
    uci: str
    my_color: str = "white"
    ply: int = 1
    prev_cls: str | None = None


@app.get("/health")
def health() -> dict[str, str]:
    # "service" lets a launcher confirm it is actually talking to chess-coach, not some other
    # app that happens to be using the same port (e.g. another local project with the same default).
    return {"status": "ok", "env": settings.app_env, "service": "chess-coach"}


@app.post("/api/heartbeat", status_code=204)
def heartbeat() -> None:
    lifecycle.beat()


@app.post("/api/closing", status_code=204)
def closing() -> None:
    lifecycle.closing()


@app.post("/api/sync")
def sync(conn: Conn) -> dict:
    if not settings.chesscom_username:
        raise HTTPException(400, "CHESSCOM_USERNAME is not set in .env")
    name = settings.chesscom_username
    try:
        with chesscom.make_client() as client:
            added = chesscom.sync_games(conn, client, name, int(time.time()))
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(
                404, f"chess.com has no user named {name!r}. Check CHESSCOM_USERNAME."
            ) from exc
        raise HTTPException(
            502, f"chess.com answered {exc.response.status_code}; try again later."
        ) from exc
    except httpx.TransportError as exc:
        raise HTTPException(502, f"Could not reach chess.com: {exc}") from exc
    return {"added": added}


@app.get("/api/games")
def games(conn: Conn, limit: int = 100, offset: int = 0) -> list[dict]:
    return db.list_games(conn, limit, offset)


@app.get("/api/games/{uuid}")
def game(uuid: str, conn: Conn) -> dict:
    row = db.get_game(conn, uuid)
    if row is None:
        raise HTTPException(404, f"Game {uuid} not found")
    return row


@app.get("/api/games/{uuid}/moves")
def game_moves(uuid: str, conn: Conn) -> dict:
    row = game(uuid, conn)
    return {"game": {k: v for k, v in row.items() if k != "pgn"}, **pgn.moves(row["pgn"])}


@app.post("/api/games/{uuid}/analyze")
def analyze(uuid: str, conn: Conn, analyzer: Az) -> dict:
    game(uuid, conn)  # 404 if unknown
    analyzer.enqueue([uuid])
    return analyzer.get_status(uuid)


@app.get("/api/games/{uuid}/review")
def game_review(uuid: str, conn: Conn, analyzer: Az) -> dict:
    row = game(uuid, conn)
    stored = db.get_analysis(conn, uuid)
    if stored is None:
        return {"status": analyzer.get_status(uuid) or {"state": "none"}, "review": None}
    parsed = pgn.moves(row["pgn"])
    rv = review.build(parsed["start_fen"], parsed["moves"], stored["positions"])
    explain.annotate(rv, row["my_color"], explain.start_clock(row["time_control"]))
    return {"status": {"state": "done", "depth": stored["depth"]}, "review": rv}


@app.post("/api/analyze/recent")
def analyze_recent(conn: Conn, analyzer: Az, n: int = 20) -> dict:
    uuids = db.unanalyzed_uuids(conn, n)
    return {"queued": analyzer.enqueue(uuids), **analyzer.overview()}


@app.get("/api/explore/legal")
def explore_legal(fen: str) -> dict:
    try:
        return {"dests": explore.legal_dests(fen)}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/explore/move")
def explore_move(body: ExploreMove, explorer: Ex) -> dict:
    try:
        return explorer.play(body.fen, body.uci, body.my_color, body.ply, body.prev_cls)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/training/puzzles")
def training_puzzles() -> list[dict]:
    return [training.public(p) for p in training.load(settings.puzzles_path).values()]


@app.post("/api/training/move")
def training_move(body: TrainingMove, trainer: Tr) -> dict:
    puzzle = training.load(settings.puzzles_path).get(body.id)
    if puzzle is None:
        raise HTTPException(404, f"Puzzle {body.id} not found")
    color = "white" if puzzle["fen"].split()[1] == "w" else "black"
    try:
        result = trainer.play(body.fen, body.uci, color, body.done + 1, None)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    remaining = puzzle["moves"] - body.done
    verdict = training.judge(puzzle["goal"], result["move"], remaining)
    solved = verdict != "wrong" and (remaining <= 1 or result["over"] == "checkmate")
    answer = {**result, "verdict": verdict, "solved": solved, "reply": None}
    if solved:
        answer["idea"] = puzzle["idea"]
    elif verdict != "wrong" and result["move"]["reply_pv"]:
        uci = result["move"]["reply_pv"][0]
        after = trainer.play(result["fen"], uci, color, body.done + 2, None)
        answer["reply"] = {k: after[k] for k in ("fen", "dests", "check", "over")}
        answer["reply"] |= {"uci": uci, "san": after["move"]["san"]}
    return answer


@app.get("/api/profile")
def player_profile(conn: Conn, limit: int = 200) -> dict:
    return profile.build(conn, limit)


@app.get("/api/analyze/status")
def analyze_status(analyzer: Az) -> dict:
    return analyzer.overview()


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
