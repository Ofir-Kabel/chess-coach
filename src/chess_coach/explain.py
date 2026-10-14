"""Plain-English coaching for each move, built from engine lines plus simple board facts.

Rule: tactical claims ("wins a knight", "allows mate") are only made when the engine's
own line shows them. Static board checks (hanging pieces, king squares) are used for
board highlights, not for claims.
"""

import chess

from .review import pv_san

VALUES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
GOOD = {"great", "best", "excellent", "good"}
BAD = {"inaccuracy", "mistake", "miss", "blunder"}
QUIET_HORIZON = 6  # plies of the engine line used to judge material

# tag -> (principle name, one-line lesson). Order = priority when several tags apply.
PRINCIPLES = {
    "allowed_mate": (
        "King safety",
        "Before every move, look at all checks your opponent could give. "
        "A move that ignores a mating threat loses on the spot.",
    ),
    "missed_mate": (
        "Checks, captures, threats",
        "Always look at forcing moves first: checks, then captures, then threats. "
        "They can end the game immediately.",
    ),
    "hanging_piece": (
        "Blunder check",
        "Before you let go of a piece, ask: can it be taken? "
        "Count attackers and defenders on its square.",
    ),
    "missed_threat": (
        "What does my opponent want?",
        "After every enemy move, ask what it attacks. Deal with threats before your own plans.",
    ),
    "allowed_fork": (
        "Watch for forks",
        "Knights and queens can attack two pieces at once. "
        "Don't leave valuable pieces where one move hits both.",
    ),
    "missed_fork": (
        "Look for double attacks",
        "A move that attacks two things at once usually wins one of them.",
    ),
    "missed_capture": (
        "Take free material",
        "Scan for enemy pieces that are undefended or attacked more times than defended.",
    ),
    "lost_material": (
        "Count the exchange",
        "Before trading, count who ends up with more material at the end of the sequence.",
    ),
    "king_safety": (
        "Castle early",
        "Get your king out of the center and behind pawns, usually by move 10.",
    ),
    "development": (
        "Opening principles",
        "Develop knights and bishops, fight for the center, castle. "
        "Avoid moving one piece twice or bringing the queen out early.",
    ),
    "endgame": (
        "Endgame technique",
        "In the endgame the king is a fighter: bring it to the center and push passed pawns.",
    ),
    "positional": (
        "Improve your worst piece",
        "When there is no tactic, find your least active piece and give it a better square.",
    ),
}
WEAKNESS_TAGS = tuple(PRINCIPLES)


def color_of(name: str) -> chess.Color:
    return chess.WHITE if name == "white" else chess.BLACK


def piece_name(piece: chess.Piece | None) -> str:
    return chess.piece_name(piece.piece_type) if piece else "piece"


def material(board: chess.Board, color: chess.Color) -> int:
    return sum(
        VALUES[p.piece_type]
        for p in board.piece_map().values()
        if p.color == color and p.piece_type in VALUES
    )


def balance(board: chess.Board, pov: chess.Color) -> int:
    return material(board, pov) - material(board, not pov)


def material_swing(fen: str, pv: list[str], pov: chess.Color) -> int:
    """Change in material balance for `pov` along the engine line, measured at a quiet point
    (never in the middle of a capture sequence)."""
    board = chess.Board(fen)
    start = balance(board, pov)
    moves = [chess.Move.from_uci(u) for u in pv[:QUIET_HORIZON]]
    states, caps = [start], []
    for mv in moves:
        caps.append(board.is_capture(mv))
        board.push(mv)
        states.append(balance(board, pov))
    for k in range(len(moves), -1, -1):
        if k == len(moves) or not caps[k]:
            return states[k] - start
    return 0


def immediate_swing(fen: str, moves: list[str], pov: chess.Color) -> int:
    """Material change for `pov` after exactly these moves (no quiet-point search)."""
    board = chess.Board(fen)
    start = balance(board, pov)
    for uci in moves:
        board.push_uci(uci)
    return balance(board, pov) - start


def material_words(n: int) -> str:
    n = abs(n)
    if n >= 9:
        return "about a queen's worth of material"
    if n >= 5:
        return "about a rook's worth of material"
    if n >= 3:
        return "a piece"
    return "about two pawns' worth of material" if n == 2 else "a pawn"


def fork_targets(board: chess.Board, square: chess.Square) -> list[chess.Square]:
    """Enemy pieces the piece on `square` attacks that it would win: the king, anything
    worth more than the attacker, or anything undefended."""
    attacker = board.piece_at(square)
    if attacker is None:
        return []
    own_value = VALUES.get(attacker.piece_type, 0)
    out = []
    for sq in board.attacks(square):
        target = board.piece_at(sq)
        if target is None or target.color == attacker.color:
            continue
        if (
            target.piece_type == chess.KING
            or target.piece_type != chess.PAWN
            and (VALUES[target.piece_type] > own_value or not board.attackers(target.color, sq))
        ):
            out.append(sq)
    return out


def hanging(board: chess.Board, color: chess.Color) -> list[chess.Square]:
    """Non-pawn pieces of `color` attacked and undefended, or attacked by something cheaper."""
    out = []
    for sq, p in board.piece_map().items():
        if p.color != color or p.piece_type in (chess.PAWN, chess.KING):
            continue
        attackers = board.attackers(not color, sq)
        if not attackers:
            continue
        cheapest = min(VALUES.get(board.piece_at(a).piece_type, 100) for a in attackers)
        if not board.attackers(color, sq) or cheapest < VALUES[p.piece_type]:
            out.append(sq)
    return out


def king_zone(board: chess.Board) -> dict:
    """Squares around the king of the side to move: attacked, blocked by own pieces, or free."""
    color = board.turn
    ksq = board.king(color)
    if ksq is None:
        return {"king": None, "danger": [], "blocked": [], "escape": []}
    probe = board.copy(stack=False)
    probe.remove_piece_at(ksq)  # so the king doesn't shield squares behind it
    danger, blocked, escape = [], [], []
    for sq in chess.SquareSet(chess.BB_KING_ATTACKS[ksq]):
        occupant = board.piece_at(sq)
        if occupant and occupant.color == color:
            blocked.append(sq)
        elif probe.is_attacked_by(not color, sq):
            danger.append(sq)
        else:
            escape.append(sq)
    names = chess.square_name
    return {
        "king": names(ksq),
        "danger": [names(s) for s in danger],
        "blocked": [names(s) for s in blocked],
        "escape": [names(s) for s in escape],
    }


def phase(board: chess.Board, ply: int) -> str:
    non_pawn = sum(
        VALUES[p.piece_type]
        for p in board.piece_map().values()
        if p.piece_type not in (chess.PAWN, chess.KING)
    )
    queens = bool(board.pieces(chess.QUEEN, chess.WHITE) | board.pieces(chess.QUEEN, chess.BLACK))
    if non_pawn <= 20 or (not queens and non_pawn <= 26):
        return "endgame"
    return "opening" if ply <= 20 else "middlegame"


def mate_in(score: dict, pov: chess.Color) -> int | None:
    """Positive N if `pov` mates in N, negative if `pov` gets mated, else None."""
    if "mate" not in score or "winner" in score:
        return None
    n = score["mate"] if pov == chess.WHITE else -score["mate"]
    return n


def explain_move(r: dict, my_color: str, start_clock: float | None) -> dict:
    pov = color_of(r["color"])
    mine = r["color"] == my_color
    your = "your" if mine else "their"
    you = "you" if mine else "they"
    before = chess.Board(r["fen_before"])
    after = chess.Board(r["fen_after"])
    move = chess.Move.from_uci(r["uci"])
    moved = before.piece_at(move.from_square)
    ph = phase(before, r["ply"])
    tags: list[str] = []
    reasons: list[str] = []
    best_reason = None
    sq = chess.square_name

    # ---- what was wrong with the move played ----
    if r["cls"] in BAD:
        reply = r["reply_pv"]
        reply_san = pv_san(r["fen_after"], reply) if reply else []
        mate = mate_in(r["eval_after"], pov)
        # measured from before the move, so a fair trade (NxN, xN) nets to zero
        swing = material_swing(r["fen_before"], [r["uci"], *reply], pov)
        if mate is not None and mate < 0:
            line = " ".join(reply_san[: 2 * abs(mate) - 1])
            reasons.append(f"This allows checkmate in {abs(mate)}: {line}.")
            tags.append("allowed_mate")
        elif (
            reply
            and after.is_capture(chess.Move.from_uci(reply[0]))
            and swing <= -1
            and (immediate_swing(r["fen_before"], [r["uci"], reply[0]], pov) <= -1)
        ):
            rmove = chess.Move.from_uci(reply[0])
            victim = after.piece_at(rmove.to_square)
            name = piece_name(victim)
            if rmove.to_square == move.to_square:
                if not after.attackers(pov, move.to_square):
                    reasons.append(
                        f"{your.capitalize()} {name} on {sq(move.to_square)} is undefended, "
                        f"so {reply_san[0]} simply takes it."
                    )
                else:
                    reasons.append(
                        f"{reply_san[0]} wins {your} {name}: on {sq(move.to_square)} it is "
                        "attacked more times than it is defended."
                    )
                tags.append("hanging_piece")
            elif before.is_attacked_by(not pov, rmove.to_square):
                reasons.append(
                    f"{your.capitalize()} {name} on {sq(rmove.to_square)} was already under attack "
                    f"and this move didn't save it. {reply_san[0]} takes it."
                )
                tags.append("missed_threat")
            else:
                reasons.append(
                    f"This leaves {your} {name} on {sq(rmove.to_square)} unprotected: "
                    f"{reply_san[0]} wins it."
                )
                tags.append("hanging_piece")
        if not tags and reply:
            probe = after.copy(stack=False)
            rmove = chess.Move.from_uci(reply[0])
            probe.push(rmove)
            targets = fork_targets(probe, rmove.to_square)
            if len(targets) >= 2:
                names = " and ".join(
                    f"{piece_name(probe.piece_at(t))} on {sq(t)}" for t in targets[:2]
                )
                reasons.append(f"This allows {reply_san[0]}, a fork: it attacks {your} {names}.")
                tags.append("allowed_fork")
        if not tags and swing <= -2:
            line = " ".join(reply_san[:4])
            reasons.append(f"After {line}, {you} lose {material_words(swing)}.")
            tags.append("lost_material")
        if not tags and ph == "opening" and moved:
            if moved.piece_type == chess.QUEEN and r["ply"] <= 12 and not before.is_capture(move):
                reasons.append(
                    "Bringing the queen out this early lets the opponent attack it "
                    "while developing their own pieces."
                )
                tags.append("development")
            elif moved.piece_type == chess.KING and not before.is_castling(move):
                reasons.append(
                    "Moving the king in the opening gives up castling and leaves it in the center."
                )
                tags.append("king_safety")
            elif (
                moved.piece_type in (chess.KNIGHT, chess.BISHOP)
                and chess.square_rank(move.from_square) not in (0, 7)
                and not before.is_capture(move)
            ):
                reasons.append(
                    "This moves the same piece twice while other pieces are still at home."
                )
                tags.append("development")
        if not tags:
            if r["cls"] == "miss":
                who = "Your opponent" if mine else "You"
                reasons.append(f"{who} just made a mistake, and this move doesn't punish it.")
            elif reply_san:
                reasons.append(f"It gives the opponent a better game after {reply_san[0]}.")

    # ---- what the best move would have done ----
    best_uci = r["best_uci"]
    if best_uci and best_uci != r["uci"] and r["lines"]:
        line = r["lines"][0]
        best = chess.Move.from_uci(best_uci)
        bsan = r["best_san"]
        mate = mate_in(line["score"], pov)
        bswing = material_swing(r["fen_before"], line["pv"], pov)
        probe = before.copy(stack=False)
        probe.push(best)
        targets = fork_targets(probe, best.to_square)
        threatened = hanging(before, pov)
        if mate is not None and mate > 0:
            best_reason = (
                f"{bsan} leads to checkmate in {mate}: {' '.join(line['pv_san'][: 2 * mate - 1])}."
            )
            tag = "missed_mate"
        elif before.is_capture(best) and bswing >= 1:
            victim = before.piece_at(best.to_square)
            free = not before.attackers(not pov, best.to_square)
            extra = ", and it was undefended" if free else ""
            best_reason = f"{bsan} wins the {piece_name(victim)} on {sq(best.to_square)}{extra}."
            tag = "missed_capture"
        elif len(targets) >= 2 and bswing >= 1:
            names = " and ".join(f"{piece_name(probe.piece_at(t))}" for t in targets[:2])
            best_reason = f"{bsan} is a double attack on the {names}; one of them falls."
            tag = "missed_fork"
        elif best.from_square in threatened and move.from_square != best.from_square:
            name = piece_name(before.piece_at(best.from_square))
            best_reason = f"{bsan} moves the attacked {name} to safety."
            tag = "missed_threat"
        elif bswing >= 2:
            best_reason = f"{bsan} wins {material_words(bswing)}: {' '.join(line['pv_san'][:5])}."
            tag = "missed_capture"
        elif before.is_castling(best):
            best_reason = f"{bsan} castles: the king gets safe and the rook joins the game."
            tag = "king_safety"
        elif (
            ph == "opening"
            and before.piece_at(best.from_square).piece_type in (chess.KNIGHT, chess.BISHOP)
            and chess.square_rank(best.from_square) in (0, 7)
        ):
            best_reason = f"{bsan} develops a new piece."
            tag = "development"
        else:
            best_reason = f"The engine prefers {bsan}: {' '.join(line['pv_san'][:5])}."
            tag = None
        # a stronger missed-chance tag outranks a generic one on the played move
        if r["cls"] in BAD and tag and tag not in tags:
            tags.append(tag)
    if r["cls"] in BAD and not tags:
        tags.append("endgame" if ph == "endgame" else "positional")

    # ---- time pressure ----
    pressure = bool(
        start_clock and r["clock"] is not None and r["clock"] < max(30.0, 0.1 * start_clock)
    )
    if pressure and r["cls"] in BAD:
        m, s = divmod(int(r["clock"]), 60)
        reasons.append(
            f"Only {m}:{s:02d} was left on the clock. Time pressure makes errors far more likely."
        )

    tags.sort(key=WEAKNESS_TAGS.index)
    primary = tags[0] if tags else None
    if r["cls"] in GOOD:
        if after.is_checkmate():
            reasons.append("Checkmate!")
        elif r["cls"] == "great":
            reasons.append("The only move that keeps the position together. Well found!")
        elif (
            before.is_capture(move)
            and material_swing(r["fen_before"], [r["uci"], *r["reply_pv"]], pov) >= 1
        ):
            reasons.append("This wins material.")
    principle = None
    if primary:
        name, text = PRINCIPLES[primary]
        principle = {"tag": primary, "name": name, "text": text}
    return {
        "reasons": reasons,
        "best_reason": best_reason,
        "tags": tags if mine else [],
        "principle": principle,
        "phase": ph,
        "time_pressure": pressure,
        "marks": {
            "hanging": [sq(s) for c in (chess.WHITE, chess.BLACK) for s in hanging(after, c)],
            "king": king_zone(after),
        },
    }


def annotate(rv: dict, my_color: str, start_clock: float | None) -> dict:
    """Add an "explain" block to every move of a review (in place) and return it."""
    for r in rv["moves"]:
        r["explain"] = explain_move(r, my_color, start_clock)
    start = chess.Board(rv["moves"][0]["fen_before"]) if rv["moves"] else chess.Board()
    rv["start_marks"] = {"hanging": [], "king": king_zone(start)}
    return rv


def start_clock(time_control: str) -> float | None:
    """Initial seconds from a chess.com TimeControl header ("600", "180+2"); None for daily."""
    if not time_control or "/" in time_control:
        return None
    return float(time_control.split("+")[0])
