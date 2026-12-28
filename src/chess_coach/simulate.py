"""Play out a mistake: best moves for both sides until it is clear what the mistake cost."""

import chess

from . import explain_he as he
from .explain import balance, mate_in
from .explore import Explorer

CHUNK = 6  # moves trusted from one engine line before looking again; its tail is unreliable
MAX_PLIES = 14  # when the opponent is better, so there should be something to see
QUIET_PLIES = 6  # when the mistake only lets the win slip
MATE_PLIES = 13  # play a forced mate against the player to the end if it fits in this many
WORSE_CP, LOSING_CP = -100, -300
BIG_LOSS = 3  # stop as soon as a whole piece is gone for good


def run(fen_before: str, uci: str, trainer: Explorer) -> dict:
    """Steps after the player's move `uci`, and what they add up to."""
    before = chess.Board(fen_before)
    pov = before.turn
    after = he.after_move(before, chess.Move.from_uci(uci))
    line, score = best_line(after, balance(before, pov), pov, trainer)
    steps = []
    board = after.copy(stack=False)
    for move in line:
        mine = board.turn == pov
        san = board.san(move)
        text = step_text(board, move, mine)
        lost = board.is_capture(move) and not mine
        board.push(move)
        steps.append(
            {
                "uci": move.uci(),
                "san": san,
                "mine": mine,
                "fen": board.fen(),
                "check": board.is_check(),
                "lost": lost,
                "text": text,
            }
        )
    return {"steps": steps, "outcome": outcome(before, uci, line, score, pov)}


def best_line(
    after: chess.Board, start: int, pov: chess.Color, trainer: Explorer
) -> tuple[list[chess.Move], dict]:
    """Engine moves from `after`, cut at the point where the cost of the mistake is settled."""
    board = after.copy(stack=False)
    line: list[chess.Move] = []
    score: dict = {}
    worst = 0
    settled = 0  # plies up to the last loss that was not taken back
    limit = QUIET_PLIES
    while not board.is_game_over():
        top = trainer.best(board.fen())
        score = top["score"]
        mate = mate_in(score, pov)
        mated = mate is not None and mate < 0 and len(line) - 2 * mate <= MATE_PLIES
        cp = score.get("cp", 0) * (1 if pov else -1)
        if mated:
            limit = MATE_PLIES
        elif mate is not None and mate < 0 or mate is None and cp <= WORSE_CP:
            limit = max(limit, MAX_PLIES)
        moves = [chess.Move.from_uci(u) for u in top["pv"][: MATE_PLIES if mated else CHUNK]]
        if not moves:
            break
        for i, move in enumerate(moves):
            took = board.is_capture(move) or move.promotion is not None
            board.push(move)
            line.append(move)
            if mated:
                continue
            following = moves[i + 1] if i + 1 < len(moves) else None
            if took and not taken_back(board, move, following):
                loss = start - balance(board, pov)
                if loss > worst:  # later even exchanges add nothing to the lesson
                    worst, settled = loss, len(line)
                if loss >= BIG_LOSS:
                    return line, score
            # stop on a quiet move, never in the middle of an exchange
            if len(line) >= limit and not took:
                return (line[:settled] if settled else line), score
    return (line[:settled] if settled and not board.is_checkmate() else line), score


def taken_back(board: chess.Board, move: chess.Move, following: chess.Move | None) -> bool:
    """The capture is answered with a capture, so the material count is not final yet."""
    if following is not None:
        return board.is_capture(following)
    return bool(board.attackers(board.turn, move.to_square))


def step_text(board: chess.Board, move: chess.Move, mine: bool) -> list[str]:
    facts = he.move_facts(board, move, mine)
    if mine:
        forced = board.legal_moves.count() == 1
        first = "זה המהלך החוקי היחיד שלך." if forced else "זה הטוב ביותר שנשאר לך."
        # quiet moves of the losing side need no more words
        active = board.is_capture(move) or board.gives_check(move) or move.promotion
        return [first, *facts[:2]] if active else [first]
    return facts[:3]


def outcome(
    before: chess.Board, uci: str, line: list[chess.Move], score: dict, pov: chess.Color
) -> dict:
    """The bottom line of the simulation, counted from the moves that were played."""
    board = before.copy(stack=False)
    lost: list[int] = []
    won: list[int] = []
    promoted = None
    for move in (chess.Move.from_uci(uci), *line):
        mine = board.turn == pov
        if board.is_capture(move):
            victim = (
                chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
            )
            (won if mine else lost).append(victim)
        if move.promotion and not mine:
            promoted = move.promotion
        board.push(move)
    if board.is_checkmate() and board.turn == pov:
        n = (len(line) + 1) // 2
        return {"kind": "mated", "text": f"הטעות עלתה במשחק: היריב נתן מט תוך {moves_word(n)}."}
    if board.is_game_over() and not board.is_checkmate():
        why = "פט" if board.is_stalemate() else "לא נשארו כלים שיכולים לתת מט"
        return {"kind": "draw", "text": f"תיקו: {why}. הניצחון שהיה לך נעלם."}
    words = he.score_words(score, pov)
    crowned = f"היריב הכתיר רגלי ל{he.NAMES[promoted]}" if promoted else ""
    if balance(before, pov) - balance(board, pov) >= 1:
        text = f"איבדת {names(lost)}" if lost else crowned
        if won:
            text += f", וקיבלת בתמורה {names(won)}"
        if lost and crowned:
            text += f". {crowned}"
        return {"kind": "material", "text": f"הטעות עלתה בחומר: {text}. {words}."}
    mate = mate_in(score, pov)
    if mate is not None and mate > 0:
        text = f"המלך היריב הרוויח זמן. עדיין {words}, אבל לא בזמן שהתרגיל דורש."
        return {"kind": "slower", "text": text}
    material = "החומר נשאר שווה למה שהיה" if lost or won else "אף כלי לא נאכל"
    if (mate or 0) < 0 or score.get("cp", 0) * (1 if pov else -1) <= LOSING_CP:
        return {"kind": "worse", "text": f"{material}, אבל {words}: העמדה שלך לא מחזיקה."}
    text = f"{material}. הטעות היא שההזדמנות נעלמה: גם אחרי ההמשך הטוב ביותר {words}."
    return {"kind": "missed", "text": text}


def moves_word(n: int) -> str:
    return "מהלך אחד" if n == 1 else f"{n} מהלכים"


def names(kinds: list[int]) -> str:
    """Captured pieces in words, most valuable first: "צריח, 2 רגלים"."""
    plural = {
        chess.PAWN: "רגלים",
        chess.KNIGHT: "פרשים",
        chess.BISHOP: "רצים",
        chess.ROOK: "צריחים",
        chess.QUEEN: "מלכות",
    }
    parts = []
    for kind in sorted(set(kinds), reverse=True):
        n = kinds.count(kind)
        parts.append(he.NAMES[kind] if n == 1 else f"{n} {plural[kind]}")
    if len(parts) == 1:
        return parts[0]
    joint = "ו-" if parts[-1][0].isdigit() else "ו"
    return ", ".join(parts[:-1]) + f" {joint}{parts[-1]}"
