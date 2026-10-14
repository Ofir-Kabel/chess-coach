"""Background queue that analyses games one at a time with a single Stockfish process."""

import logging
import queue
import sqlite3
import threading
import time
from collections.abc import Callable

import chess.engine

from . import db, engine, pgn, review

log = logging.getLogger(__name__)


class Analyzer:
    def __init__(
        self,
        conn: sqlite3.Connection,
        engine_factory: Callable[[], chess.engine.SimpleEngine],
        depth: int,
        max_seconds: float = 1.0,
    ) -> None:
        self.conn = conn
        self.engine_factory = engine_factory
        self.depth = depth
        self.max_seconds = max_seconds
        self.queue: queue.Queue[str] = queue.Queue()
        self.status: dict[str, dict] = {}
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None

    def enqueue(self, uuids: list[str]) -> int:
        added = 0
        with self.lock:
            for uuid in uuids:
                state = self.status.get(uuid, {}).get("state")
                if state in ("queued", "running"):
                    continue
                self.status[uuid] = {"state": "queued", "done": 0, "total": 0}
                self.queue.put(uuid)
                added += 1
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(target=self._run, daemon=True, name="analyzer")
                self.thread.start()
        return added

    def get_status(self, uuid: str) -> dict | None:
        return self.status.get(uuid)

    def overview(self) -> dict:
        states = [s["state"] for s in self.status.values()]
        return {s: states.count(s) for s in ("queued", "running", "done", "error")}

    def _run(self) -> None:
        eng = None
        try:
            while True:
                try:
                    uuid = self.queue.get(timeout=30)
                except queue.Empty:
                    return  # idle: release the engine; enqueue() restarts the thread
                if eng is None:
                    eng = self.engine_factory()
                if not self._analyse_one(eng, uuid):
                    eng = None  # engine process died; open a fresh one for the next game
        except Exception:
            log.exception("Analyzer thread crashed")
            raise
        finally:
            if eng is not None:
                eng.quit()

    def _analyse_one(self, eng: chess.engine.SimpleEngine, uuid: str) -> bool:
        """Returns False if the engine process died and must be reopened."""
        st = self.status[uuid]
        st["state"] = "running"
        try:
            game = db.get_game(self.conn, uuid)
            if game is None:
                raise LookupError(f"Game {uuid} not found")

            def progress(done: int, total: int) -> None:
                st["done"], st["total"] = done, total

            positions = engine.analyse_game(
                eng, game["pgn"], self.depth, self.max_seconds, progress
            )
            parsed = pgn.moves(game["pgn"])
            rv = review.build(parsed["start_fen"], parsed["moves"], positions)
            acc = rv["summary"][game["my_color"]]["accuracy"]
            db.save_analysis(self.conn, uuid, self.depth, positions, acc, int(time.time()))
            st["state"] = "done"
        except Exception as exc:
            log.exception("Analysis failed for %s", uuid)
            st["state"] = "error"
            st["error"] = f"{type(exc).__name__}: {exc}"
            return not isinstance(exc, chess.engine.EngineTerminatedError)
        return True
