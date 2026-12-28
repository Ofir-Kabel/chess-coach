"""HTTP API."""

import sqlite3
import time
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Annotated

import chess
import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .. import (
    __version__,
    chesscom,
    courses,
    db,
    engine,
    explain,
    explain_he,
    explore,
    pgn,
    profile,
    review,
    simulate,
    training,
    training_play,
)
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


class TrainingAttempt(BaseModel):
    id: str
    course: str
    clean: bool  # solved with no wrong move, and without opening the solution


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


def get_puzzle(pid: str) -> dict:
    puzzle = training.load(settings.puzzles_path).get(pid)
    if puzzle is None:
        raise HTTPException(404, f"Puzzle {pid} not found")
    return puzzle


def training_page(puzzle: dict, course: str) -> dict:
    """A puzzle with the lesson that goes with it, ready for the page."""
    own = course if course in courses.BY_ID else puzzle["courses"][0]
    lesson = courses.BY_ID[own]
    return {
        **training.public(puzzle),
        "course": course,
        "lesson": {"title": lesson.title, "idea": lesson.idea, "mistake": lesson.mistake},
        "dests": explore.legal_dests(puzzle["fen"]),
        "check": chess.Board(puzzle["fen"]).is_check(),
    }


@app.get("/api/training")
def training_home(conn: Conn) -> dict:
    tags = [w["tag"] for w in profile.build(conn)["weaknesses"]]
    return training.overview(conn, settings.puzzles_path, tags, int(time.time()))


@app.get("/api/training/next")
def training_next(
    conn: Conn, course: str, offset: int = 0, piece: str | None = None, after: str | None = None
) -> dict:
    try:
        puzzle = training.next_puzzle(
            conn, settings.puzzles_path, course, int(time.time()), offset, piece, after
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    page = training_page(puzzle, course) if puzzle else None
    return {"puzzle": page, "rating": training.current_rating(conn)}


@app.get("/api/training/puzzles/{pid}/hints")
def training_hints(pid: str, course: str, done: int = 0) -> list[str]:
    puzzle = get_puzzle(pid)
    if not 0 <= done < puzzle["moves"]:
        raise HTTPException(400, f"Puzzle {pid} has no step {done}")
    own = course if course in courses.BY_ID else puzzle["courses"][0]
    return explain_he.hints(puzzle, courses.BY_ID[own].look, done)


@app.get("/api/training/puzzles/{pid}/solution")
def training_solution(pid: str) -> list[dict]:
    return explain_he.solution_steps(get_puzzle(pid))


@app.post("/api/training/attempt")
def training_attempt(body: TrainingAttempt, conn: Conn) -> dict:
    puzzle = get_puzzle(body.id)
    return training.record(conn, puzzle, body.course, body.clean, int(time.time()))


@app.post("/api/training/move")
def training_move(body: TrainingMove, trainer: Tr) -> dict:
    puzzle = get_puzzle(body.id)
    if not 0 <= body.done < puzzle["moves"]:
        raise HTTPException(400, f"Puzzle {body.id} has no step {body.done}")
    try:
        return training_play.play(puzzle, body.fen, body.uci, body.done, trainer)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/training/simulate")
def training_simulate(body: TrainingMove, trainer: Tr) -> dict:
    """What happens after a wrong move when both sides then play their best."""
    get_puzzle(body.id)
    board = explore.parse_board(body.fen)
    if body.uci not in {m.uci() for m in board.legal_moves}:
        raise HTTPException(400, f"{body.uci} is not legal in this position")
    return simulate.run(body.fen, body.uci, trainer)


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
