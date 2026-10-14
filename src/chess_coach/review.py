"""Turn raw engine output into a per-move game review.

Win% and accuracy use the published lichess formulas (chess.com's are not public),
so numbers will be close to, but not identical with, chess.com Game Review.
"""

import math

import chess

CLASSES = (
    "great",
    "best",
    "excellent",
    "good",
    "inaccuracy",
    "mistake",
    "miss",
    "blunder",
)


def win_pct(score: dict, pov: str) -> float:
    """Winning chances 0..100 for `pov` ("white"/"black") from a white-POV score."""
    if "winner" in score:
        white = 100.0 if score["winner"] == "white" else 0.0
    elif "mate" in score:
        white = 100.0 if score["mate"] > 0 else 0.0
    else:
        cp = max(-1000, min(1000, score["cp"]))
        white = 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)
    return white if pov == "white" else 100 - white


def move_accuracy(drop: float) -> float:
    return max(0.0, min(100.0, 103.1668 * math.exp(-0.04354 * drop) - 3.1669))


def classify(drop: float, is_best: bool, only_move: bool) -> str:
    if is_best:
        return "great" if only_move else "best"
    if drop < 2:
        return "excellent"
    if drop < 5:
        return "good"
    if drop < 10:
        return "inaccuracy"
    if drop < 20:
        return "mistake"
    return "blunder"


def game_accuracy(accs: list[float]) -> float | None:
    """Average of arithmetic and harmonic mean, so a few blunders pull the score down."""
    if not accs:
        return None
    arith = sum(accs) / len(accs)
    harm = len(accs) / sum(1 / max(a, 1.0) for a in accs)
    return round((arith + harm) / 2, 1)


def pv_san(fen: str, pv: list[str]) -> list[str]:
    board = chess.Board(fen)
    out = []
    for uci in pv:
        move = chess.Move.from_uci(uci)
        out.append(board.san(move))
        board.push(move)
    return out


def move_record(
    *,
    ply: int,
    color: str,
    san: str,
    uci: str,
    fen_before: str,
    fen_after: str,
    before: dict,
    after: dict,
    prev_cls: str | None = None,
    clock: float | None = None,
) -> dict:
    """One reviewed move. before/after are engine.analyse_position() results."""
    pov = color
    wp_before = win_pct(before["score"], pov)
    wp_after = win_pct(after["score"], pov)
    drop = max(0.0, wp_before - wp_after)
    lines = before["lines"]
    best_uci = lines[0]["pv"][0] if lines else None
    is_best = uci == best_uci
    # "great" = a quiet only-move; captures and check evasions are too obvious to count
    board = chess.Board(fen_before)
    obvious = board.is_check() or board.is_capture(chess.Move.from_uci(uci))
    only_move = (
        is_best
        and not obvious
        and len(lines) >= 2
        and win_pct(lines[0]["score"], pov) - win_pct(lines[1]["score"], pov) >= 20
        and wp_after >= 30
    )
    cls = classify(drop, is_best, only_move)
    # opponent just erred and we failed to punish it, without throwing the game
    bad = ("mistake", "blunder")
    if cls in bad and prev_cls in bad and wp_after >= 30:
        cls = "miss"
    return {
        "ply": ply,
        "color": pov,
        "san": san,
        "uci": uci,
        "fen_before": fen_before,
        "eval_before": before["score"],
        "eval_after": after["score"],
        "wp_before": round(wp_before, 1),
        "wp_after": round(wp_after, 1),
        "drop": round(drop, 1),
        "cls": cls,
        "accuracy": round(move_accuracy(drop), 1),
        "best_uci": best_uci,
        "best_san": pv_san(fen_before, [best_uci])[0] if best_uci else None,
        "lines": [
            {"score": ln["score"], "pv_san": pv_san(fen_before, ln["pv"]), "pv": ln["pv"]}
            for ln in lines
        ],
        # engine's best continuation for the opponent after the move actually played
        "reply_pv": after["lines"][0]["pv"] if after["lines"] else [],
        "reply_san": pv_san(fen_after, after["lines"][0]["pv"]) if after["lines"] else [],
        "fen_after": fen_after,
        "clock": clock,
    }


def build(start_fen: str, moves: list[dict], positions: list[dict]) -> dict:
    """moves = pgn.moves()["moves"], positions = engine.analyse_game() output."""
    if len(positions) != len(moves) + 1:
        raise ValueError(f"Expected {len(moves) + 1} positions, got {len(positions)}")
    out = []
    for i, m in enumerate(moves):
        out.append(
            move_record(
                ply=m["ply"],
                color=m["color"],
                san=m["san"],
                uci=m["uci"],
                fen_before=start_fen if i == 0 else moves[i - 1]["fen"],
                fen_after=m["fen"],
                before=positions[i],
                after=positions[i + 1],
                prev_cls=out[-1]["cls"] if out else None,
                clock=m["clock"],
            )
        )
    summary = {}
    for color in ("white", "black"):
        mine = [r for r in out if r["color"] == color]
        summary[color] = {
            "accuracy": game_accuracy([r["accuracy"] for r in mine]),
            "counts": {c: sum(r["cls"] == c for r in mine) for c in CLASSES},
        }
    return {"start_score": positions[0]["score"], "moves": out, "summary": summary}
