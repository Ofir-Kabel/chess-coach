"""One training move: the known solution answers at once, anything else goes to the engine."""

import chess

from . import explain_he, training
from .explore import Explorer, legal_dests, parse_board


def play(puzzle: dict, fen: str, uci: str, done: int, trainer: Explorer) -> dict:
    """Verdict, explanation and the opponent's answer for one player move."""
    board = parse_board(fen)
    try:
        move = chess.Move.from_uci(uci)
    except ValueError as exc:
        raise ValueError(f"Bad move {uci!r}: {exc}") from exc
    if move not in board.legal_moves:
        raise ValueError(f"{uci} is not legal in this position")
    scripted = training.script_fen(puzzle, done) == board.fen()
    san = board.san(move)
    after = explain_he.after_move(board, move)
    left = puzzle["moves"] - done
    base = {"san": san, "uci": uci, "fen": after.fen(), "check": after.is_check()}
    if scripted and puzzle["line"][2 * done] == uci:
        text = explain_he.why_good(puzzle, done)
        rest = puzzle["line"][2 * done + 1 :]
        return finish(base, "best", text, after, rest[0] if rest else None, left)
    if after.is_checkmate():
        return finish(base, "best", explain_he.move_facts(board, move), after, None, left)
    result = trainer.play(fen, uci, puzzle["color"], done + 1, None)["move"]
    verdict = training.judge(puzzle["goal"], result, left)
    reply = result["reply_pv"][0] if result["reply_pv"] else None
    if verdict == "wrong":
        text = explain_he.why_wrong(result, puzzle["goal"], left)
        return {
            **base,
            "verdict": verdict,
            "text": text,
            "solved": False,
            "reply": answer(after, reply),
        }
    text = explain_he.move_facts(board, move)
    if verdict == "good":
        text.append("בתרגיל הזה יש גם מהלך מדויק יותר. תראה אותו בפתרון.")
    return finish(base, verdict, text, after, reply, left)


def finish(
    base: dict, verdict: str, text: list[str], after: chess.Board, reply: str | None, left: int
) -> dict:
    solved = after.is_checkmate() or left <= 1 or reply is None
    return {
        **base,
        "verdict": verdict,
        "text": text,
        "solved": solved,
        "reply": None if solved else answer(after, reply),
    }


def answer(board: chess.Board, uci: str | None) -> dict | None:
    """The opponent's move, with everything the page needs to show it."""
    if uci is None:
        return None
    move = chess.Move.from_uci(uci)
    end = explain_he.after_move(board, move)
    return {
        "uci": uci,
        "san": board.san(move),
        "text": explain_he.reply_facts(board, move),
        "fen": end.fen(),
        "dests": legal_dests(end.fen()),
        "check": end.is_check(),
    }
