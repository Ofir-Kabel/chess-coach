"""Hebrew explanations for training moves.

Same rule as explain.py: a claim about what a move wins or allows is made only when the known
solution or the engine line shows it. Everything else is a fact read off the board.
"""

import chess

from .explain import VALUES, balance, fork_targets, mate_in, material_swing
from .review import pv_san

NAMES = {
    chess.PAWN: "רגלי",
    chess.KNIGHT: "פרש",
    chess.BISHOP: "רץ",
    chess.ROOK: "צריח",
    chess.QUEEN: "מלכה",
    chess.KING: "מלך",
}
FEMININE = {chess.QUEEN}
SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)
EQUAL_CP = 100
MAX_FACTS = 4


def ltr(text: str) -> str:
    """Keep chess notation left-to-right inside a Hebrew sentence."""
    return f"\u2066{text}\u2069"


def at(square: chess.Square) -> str:
    return "ב-" + ltr(chess.square_name(square))


def the(board: chess.Board, square: chess.Square) -> str:
    return f"ה{NAMES[board.piece_type_at(square)]} {at(square)}"


def by_gender(kind: int, masculine: str, feminine: str) -> str:
    return feminine if kind in FEMININE else masculine


def worth(points: int) -> str:
    n = abs(points)
    if n >= 9:
        return "חומר בשווי מלכה"
    if n >= 5:
        return "חומר בשווי צריח"
    if n >= 3:
        return "חומר בשווי כלי קל"
    return "שני רגלים" if n == 2 else "רגלי"


def after_move(board: chess.Board, move: chess.Move) -> chess.Board:
    out = board.copy(stack=False)
    out.push(move)
    return out


# ---------- single facts ----------


def mate_text(board: chess.Board) -> str:
    """Why the side to move is mated in this position."""
    ksq = board.king(board.turn)
    checkers = list(board.checkers())
    gives = by_gender(board.piece_type_at(checkers[0]), "נותן", "נותנת")
    text = f"מט! {the(board, checkers[0])} {gives} שח"
    if len(checkers) > 1:
        text += f" יחד עם {the(board, checkers[1])}, ושח כפול אי אפשר לחסום"
    parts = []
    own = [
        s for s in chess.SquareSet(chess.BB_KING_ATTACKS[ksq]) if board.color_at(s) == board.turn
    ]
    if own:
        parts.append("כלים שלו עצמו חוסמים לו " + ", ".join(ltr(chess.square_name(s)) for s in own))
    for c in checkers:
        if chess.square_distance(c, ksq) == 1:
            guards = board.attackers(not board.turn, c)
            if guards:
                guard = min(guards)
                keeps = by_gender(board.piece_type_at(guard), "שומר", "שומרת")
                parts.append(f"אי אפשר לאכול את הכלי שנותן שח, כי {the(board, guard)} {keeps} עליו")
    if len(own) < len(chess.SquareSet(chess.BB_KING_ATTACKS[ksq])):
        parts.append("כל משבצת אחרת לידו מותקפת")
    return text + ". " + "; ".join(parts) + "."


def capture_text(board: chess.Board, move: chess.Move) -> str:
    if board.is_en_passant(move):
        return "אכילה דרך הילוכו (En Passant)."
    victim = board.piece_type_at(move.to_square)
    text = f"אוכל את {the(board, move.to_square)}"
    if not after_move(board, move).attackers(not board.turn, move.to_square):
        return text + ", ואי אפשר לאכול בחזרה."
    mover = board.piece_type_at(move.from_square)
    if mover != chess.KING and VALUES[victim] > VALUES[mover]:
        return text + f", שווה יותר מה{NAMES[mover]} שאכל."
    return text + "."


def new_pin(board: chess.Board, after: chess.Board, move: chess.Move) -> str | None:
    them = after.turn
    if after.piece_type_at(move.to_square) not in SLIDERS or after.king(them) is None:
        return None
    for sq in after.attacks(move.to_square):
        if after.color_at(sq) != them or after.piece_type_at(sq) in (chess.KING, chess.PAWN):
            continue
        # pin() is the whole board for a piece that is not pinned, so ask is_pinned() first
        if board.is_pinned(them, sq) or not after.is_pinned(them, sq):
            continue
        if move.to_square in after.pin(them, sq):
            it = by_gender(after.piece_type_at(sq), "הוא לא יכול", "היא לא יכולה")
            return f"מרתק את {the(after, sq)} למלך (Pin): {it} לעזוב את הקו."
    return None


def skewer(after: chess.Board, square: chess.Square) -> str | None:
    """The piece on `square` hits a valuable piece with a lesser one behind it on the same line."""
    if after.piece_type_at(square) not in SLIDERS:
        return None
    them = after.turn
    own_value = VALUES[after.piece_type_at(square)]
    for front in after.attacks(square):
        kind = after.piece_type_at(front)
        if after.color_at(front) != them or kind not in (chess.KING, chess.QUEEN, chess.ROOK):
            continue
        if kind != chess.KING and VALUES[kind] <= own_value:
            continue
        probe = after.copy(stack=False)
        probe.remove_piece_at(front)
        for back in probe.attacks(square) & ~after.attacks(square):
            behind = probe.piece_type_at(back)
            if probe.color_at(back) != them or behind in (chess.PAWN, chess.KING):
                continue
            if kind == chess.KING or VALUES[behind] < VALUES[kind]:
                return (
                    f"שיפוד (Skewer): תוקף את {the(after, front)}, "
                    f"ומאחוריו באותו קו עומד {NAMES[behind]} {at(back)}."
                )
    return None


def discovered(board: chess.Board, after: chess.Board, move: chess.Move) -> str | None:
    us = board.turn
    for sq in chess.SquareSet(after.occupied_co[us]):
        if sq == move.to_square or after.piece_type_at(sq) not in SLIDERS:
            continue
        if board.piece_at(sq) != after.piece_at(sq):
            continue  # the castled rook
        for target in after.attacks(sq) & ~board.attacks(sq):
            kind = after.piece_type_at(target)
            if after.color_at(target) != after.turn or kind == chess.PAWN:
                continue
            if kind == chess.KING:
                return f"שח נחשף (Discovered Check): המהלך פותח קו ל{the(after, sq)[1:]}."
            if VALUES[kind] > VALUES[after.piece_type_at(sq)] or not after.attackers(
                after.turn, target
            ):
                return (
                    f"התקפה נחשפת (Discovered Attack): נפתח קו ל{the(after, sq)[1:]} "
                    f"אל {the(after, target)}."
                )
    return None


def is_passed(board: chess.Board, square: chess.Square) -> bool:
    color = board.color_at(square)
    file, rank = chess.square_file(square), chess.square_rank(square)
    for p in board.pieces(chess.PAWN, not color):
        ahead = chess.square_rank(p) > rank if color else chess.square_rank(p) < rank
        if ahead and abs(chess.square_file(p) - file) <= 1:
            return False
    return True


def pawn_text(after: chess.Board, move: chess.Move) -> str | None:
    color = not after.turn
    rank = chess.square_rank(move.to_square)
    left = 7 - rank if color else rank
    if not is_passed(after, move.to_square):
        return None
    if left == 1:
        return "רגלי חופשי במרחק מסע אחד מהכתרה."
    return f"מקדם רגלי חופשי (Passed Pawn): נשארו לו {left} מסעים להכתרה."


def king_text(board: chess.Board, after: chess.Board, mine: bool) -> str | None:
    us = board.turn
    ours, theirs = after.king(us), after.king(not us)
    if ours is None or theirs is None:
        return None
    only_pawns = not any(after.pieces(k, c) for k in range(2, 6) for c in chess.COLORS)
    df = abs(chess.square_file(ours) - chess.square_file(theirs))
    dr = abs(chess.square_rank(ours) - chess.square_rank(theirs))
    if only_pawns and (df, dr) in ((0, 2), (2, 0)):
        who = "והיריב בתור, אז הוא חייב" if mine else "ואתה בתור, אז אתה חייב"
        return f"תופס אופוזיציה (Opposition): המלכים זה מול זה {who} לפנות דרך."
    return None


def taken_squares(board: chess.Board, after: chess.Board) -> list[str]:
    """Squares the enemy king could step to before the move but not after it."""
    them = after.turn
    ksq = after.king(them)
    if ksq is None:
        return []

    def free(b: chess.Board) -> set[int]:
        probe = b.copy(stack=False)
        probe.remove_piece_at(ksq)
        return {
            s
            for s in chess.SquareSet(chess.BB_KING_ATTACKS[ksq])
            if b.color_at(s) != them and not probe.is_attacked_by(not them, s)
        }

    return [chess.square_name(s) for s in sorted(free(board) - free(after))]


def threat_text(after: chess.Board) -> str | None:
    """Mate in one that the move threatens."""
    if after.is_check():
        return None
    probe = after.copy(stack=False)
    probe.push(chess.Move.null())
    for m in probe.legal_moves:
        if after_move(probe, m).is_checkmate():
            return f"מאיים מט מיד: {ltr(probe.san(m))}."
    return None


# ---------- whole moves ----------


def move_facts(board: chess.Board, move: chess.Move, mine: bool = True) -> list[str]:
    """What the move does, most important first. `mine` is False for the opponent's moves."""
    after = after_move(board, move)
    if after.is_checkmate():
        return [mate_text(after)]
    us = board.turn
    kind = board.piece_type_at(move.from_square)
    facts: list[str] = []
    if move.promotion:
        facts.append(f"מכתיר ל{NAMES[move.promotion]}.")
    if after.is_check():
        if len(after.checkers()) > 1:
            facts.append("שח כפול (Double Check): המלך חייב לזוז.")
        else:
            n = after.legal_moves.count()
            answers = "רק תשובה חוקית אחת" if n == 1 else f"{n} תשובות חוקיות"
            facts.append(f"שח, {'וליריב' if mine else 'ולך'} יש {answers}.")
    if board.is_capture(move):
        facts.append(capture_text(board, move))
    targets = fork_targets(after, move.to_square)
    if len(targets) >= 2:
        names = " ואת ".join(the(after, t) for t in targets[:2])
        facts.append(f"מזלג (Fork): תוקף את {names}.")
    for found in (
        discovered(board, after, move),
        skewer(after, move.to_square),
        new_pin(board, after, move),
        threat_text(after),
        king_text(board, after, mine) if kind == chess.KING else None,
        pawn_text(after, move) if kind == chess.PAWN and not move.promotion else None,
    ):
        if found:
            facts.append(found)
    if board.is_castling(move):
        facts.append("הצרחה: המלך בטוח והצריח נכנס למשחק.")
    if len(targets) == 1 and not after.is_check() and not board.is_capture(move):
        facts.append(f"תוקף את {the(after, targets[0])}.")
    if (
        kind not in (chess.PAWN, chess.KING)
        and board.is_attacked_by(not us, move.from_square)
        and not after.is_attacked_by(not us, move.to_square)
    ):
        facts.append(f"מוציא את ה{NAMES[kind]} ממשבצת מותקפת למקום בטוח.")
    taken = taken_squares(board, after)
    if taken:
        facts.append(f"לוקח מהמלך {'היריב' if mine else 'שלך'}: " + ltr(", ".join(taken)) + ".")
    if not facts:
        facts.append(f"מעביר את ה{NAMES[kind]} ל-{ltr(chess.square_name(move.to_square))}.")
    return facts[:MAX_FACTS]


def reply_facts(board: chess.Board, move: chess.Move) -> str:
    """One sentence about the opponent's answer."""
    san = ltr(board.san(move))
    if board.legal_moves.count() == 1:
        return f"{san}: המהלך החוקי היחיד."
    if board.is_check():
        if board.piece_type_at(move.from_square) == chess.KING:
            how = "המלך אוכל ויוצא משח" if board.is_capture(move) else "המלך יוצא משח"
        else:
            how = "אוכל את הכלי שנתן שח" if board.is_capture(move) else "חוסם את השח"
        return f"{san}: {how}."
    if board.is_capture(move) and not board.is_en_passant(move):
        return f"{san}: אוכל את {the(board, move.to_square)}."
    return f"{san}."


def plan(board: chess.Board, line: list[str], goal: str) -> str | None:
    """Where the known solution leads, starting with the move about to be played."""
    if len(line) < 2:
        return None
    san = pv_san(board.fen(), line)
    shown = ltr(" ".join(san))
    if goal == "mate":
        return f"הרעיון: {shown}."
    us = board.turn
    end = board.copy(stack=False)
    for uci in line:
        end.push_uci(uci)
    gain = balance(end, us) - balance(board, us)
    last = chess.Move.from_uci(line[-1])
    if gain >= 1 and not end.is_attacked_by(not us, last.to_square):
        return f"הרעיון: {shown}, ובסוף הרצף הרווחת {worth(gain)}."
    return f"הרעיון: {shown}."


def score_words(score: dict, pov: chess.Color) -> str:
    """Engine evaluation in words, from the player's side."""
    mate = mate_in(score, pov)
    if mate is not None:
        return f"יש לך מט ב-{mate}" if mate > 0 else f"ליריב יש מט ב-{abs(mate)}"
    cp = score.get("cp", 0) * (1 if pov else -1)
    if cp >= 300:
        return "אתה עדיין בעמדה מנצחת"
    if cp >= EQUAL_CP:
        return "יש לך יתרון, אבל לא מכריע"
    if cp > -EQUAL_CP:
        return "העמדה מאוזנת"
    return "היריב ביתרון" if cp > -300 else "היריב בעמדה מנצחת"


def runner_up(board: chess.Board, alt: list | None, goal: str, left: int) -> str | None:
    """Why the second-best move is not enough. `alt` is [uci, score] from the library build."""
    if not alt:
        return None
    uci, value = alt
    san = ltr(board.san(chess.Move.from_uci(uci)))
    if goal == "mate":
        if value >= 100_000 - left:
            return f"גם {san} נותן מט באותו מספר מהלכים."
        if value > 90_000:
            return f"גם {san} מנצח, אבל המט מגיע מאוחר יותר."
        return f"למה לא {san}? המנוע לא מצא אחריו מט כפוי."
    if value >= 300:
        return f"גם {san} מנצח, רק בדרך פחות מדויקת."
    verdict = score_words({"cp": value}, chess.WHITE)
    return f"למה לא {san}? אחריו {verdict}."


def why_good(puzzle: dict, done: int) -> list[str]:
    """Full explanation of the known best move at step `done`."""
    board = chess.Board(puzzle["fen"])
    for uci in puzzle["line"][: 2 * done]:
        board.push_uci(uci)
    rest = puzzle["line"][2 * done :]
    notes = puzzle.get("notes")
    out = [notes[done]] if notes else []
    facts = move_facts(board, chess.Move.from_uci(rest[0]))
    out += facts[:2] if notes else facts
    alt = runner_up(board, alt_at(puzzle, done), puzzle["goal"], puzzle["moves"] - done)
    for extra in (sacrifice(board, rest), plan(board, rest, puzzle["goal"]), alt):
        if extra:
            out.append(extra)
    return out


def sacrifice(board: chess.Board, line: list[str]) -> str | None:
    """The known solution gives up the moved piece for less than it is worth."""
    if len(line) < 2:
        return None
    move, reply = chess.Move.from_uci(line[0]), chess.Move.from_uci(line[1])
    kind = board.piece_type_at(move.from_square)
    if reply.to_square != move.to_square or kind in (chess.PAWN, chess.KING):
        return None
    got = VALUES.get(board.piece_type_at(move.to_square), 0)
    if VALUES[kind] <= got:
        return None
    return f"זו הקרבה: היריב אוכל את ה{NAMES[kind]}, אבל ההמשך שווה יותר."


def alt_at(puzzle: dict, done: int) -> list | None:
    alts = puzzle.get("alts")
    return alts[done] if alts else None


def why_wrong(record: dict, goal: str, left: int) -> list[str]:
    """Why a move misses the goal, from the engine's reply to it."""
    pov = record["color"] == "white"
    before = chess.Board(record["fen_before"])
    after = chess.Board(record["fen_after"])
    move = chess.Move.from_uci(record["uci"])
    reply = record["reply_pv"]
    score = record["eval_after"]
    if after.is_stalemate():
        return ["פט (Stalemate): ליריב אין מהלך חוקי והוא לא בשח, אז המשחק נגמר בתיקו."]
    out = []
    mate = mate_in(score, pov)
    if reply:
        answer = chess.Move.from_uci(reply[0])
        out.append("היריב עונה " + reply_facts(after, answer))
        if mate is not None and mate < 0:
            line = ltr(" ".join(pv_san(record["fen_after"], reply[: 2 * abs(mate) - 1])))
            out.append(f"זה מאפשר לו מט ב-{abs(mate)}: {line}.")
        else:
            swing = material_swing(record["fen_before"], [record["uci"], *reply], pov)
            if swing <= -1:
                out.append(f"בהמשך הרצף אתה מפסיד {worth(swing)}.")
    if goal == "mate":
        if mate is not None and mate > 0:
            out.append(f"המט עדיין קיים, אבל הוא מתארך: מט ב-{mate} במקום ב-{left - 1}.")
        elif mate is None:
            if before.is_check() is False and after.is_check():
                out.append("זה שח, אבל למלך יש לאן לברוח או שאפשר לעצור אותו.")
            out.append(f"המט הכפוי הלך לאיבוד. {score_words(score, pov)}.")
    elif mate is None:
        out.append(f"אחרי המהלך {score_words(score, pov)}, ובעמדה היה מהלך חזק יותר.")
    if before.is_capture(move) and goal == "mate" and mate is None:
        out.append("אכילה לא עוזרת כאן: מט שווה יותר מכל חומר.")
    return out


def solution_steps(puzzle: dict) -> list[dict]:
    """The known solution move by move, each with its position and explanation."""
    board = chess.Board(puzzle["fen"])
    steps = []
    for i, uci in enumerate(puzzle["line"]):
        move = chess.Move.from_uci(uci)
        mine = i % 2 == 0
        text = why_good(puzzle, i // 2) if mine else ["היריב עונה " + reply_facts(board, move)]
        san = board.san(move)
        board.push(move)
        steps.append(
            {
                "uci": uci,
                "san": san,
                "mine": mine,
                "fen": board.fen(),
                "check": board.is_check(),
                "text": text,
            }
        )
    return steps


def hints(puzzle: dict, look: str, done: int) -> list[str]:
    """Three hints, from the idea to the piece. None of them gives the move itself."""
    board = chess.Board(puzzle["fen"])
    for uci in puzzle["line"][: 2 * done]:
        board.push_uci(uci)
    move = chess.Move.from_uci(puzzle["line"][2 * done])
    if after_move(board, move).is_check():
        kind = "המהלך הוא שח."
    elif board.is_capture(move):
        kind = "המהלך הוא אכילה."
    else:
        kind = "המהלך שקט: לא שח ולא אכילה."
    return [look, kind, f"הכלי שזז הוא {the(board, move.from_square)}."]
