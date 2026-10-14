import chess

from chess_coach import explain
from chess_coach.review import pv_san

AFTER_NF3 = "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2"
SCHOLAR_BEFORE_MATE = "r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4"


def fen_after(fen: str, uci: str) -> str:
    board = chess.Board(fen)
    board.push_uci(uci)
    return board.fen()


def move(fen, uci, cls, best, best_score, eval_after, reply_pv, ply=4, clock=500.0):
    return {
        "ply": ply,
        "color": "white" if chess.Board(fen).turn else "black",
        "san": pv_san(fen, [uci])[0],
        "uci": uci,
        "fen_before": fen,
        "fen_after": fen_after(fen, uci),
        "eval_before": best_score,
        "eval_after": eval_after,
        "cls": cls,
        "best_uci": best,
        "best_san": pv_san(fen, [best])[0],
        "lines": [{"score": best_score, "pv": [best], "pv_san": pv_san(fen, [best])}],
        "reply_pv": reply_pv,
        "clock": clock,
    }


def test_hanging_queen_is_explained_with_the_capturing_reply() -> None:
    r = move(AFTER_NF3, "d8h4", "blunder", "b8c6", {"cp": -30}, {"cp": 900}, ["f3h4", "b8c6"])
    ex = explain.explain_move(r, my_color="black", start_clock=600)
    assert ex["tags"][0] == "hanging_piece"
    assert "queen on h4 is undefended" in ex["reasons"][0]
    assert "Nxh4" in ex["reasons"][0]
    assert ex["principle"]["name"] == "Blunder check"


def test_even_trade_is_not_called_hanging() -> None:
    # 1.e4 e5 2.Nf3 Nc6 3.Nc3 Nf6 4.Nd5 Nxd5 5.exd5: white's Nd5 is "taken" but it was a trade
    fen = "r1bqkb1r/pppp1ppp/2n2n2/4p3/4P3/2N2N2/PPPP1PPP/R1BQKB1R w KQkq - 4 4"
    r = move(fen, "c3d5", "inaccuracy", "f1b5", {"cp": 30}, {"cp": 0}, ["f6d5", "e4d5"])
    ex = explain.explain_move(r, my_color="white", start_clock=600)
    assert "hanging_piece" not in ex["tags"]


def test_missed_mate_in_one() -> None:
    r = move(SCHOLAR_BEFORE_MATE, "a2a3", "blunder", "h5f7", {"mate": 1}, {"cp": 0}, ["a7a6"])
    ex = explain.explain_move(r, my_color="white", start_clock=600)
    assert "missed_mate" in ex["tags"]
    assert ex["best_reason"] == "Qxf7# leads to checkmate in 1: Qxf7#."


def test_opponent_moves_carry_no_weakness_tags() -> None:
    r = move(AFTER_NF3, "d8h4", "blunder", "b8c6", {"cp": -30}, {"cp": 900}, ["f3h4"])
    ex = explain.explain_move(r, my_color="white", start_clock=600)
    assert ex["tags"] == []
    assert ex["reasons"][0].startswith("Their queen")


def test_time_pressure_flag() -> None:
    r = move(AFTER_NF3, "d8h4", "blunder", "b8c6", {"cp": -30}, {"cp": 900}, ["f3h4"], clock=12)
    ex = explain.explain_move(r, my_color="black", start_clock=600)
    assert ex["time_pressure"] is True
    assert "0:12" in ex["reasons"][-1]


def test_material_swing_waits_for_a_quiet_point() -> None:
    after_qh4 = fen_after(AFTER_NF3, "d8h4")
    assert explain.material_swing(after_qh4, ["f3h4", "b8c6"], chess.BLACK) == -9


def test_king_zone_back_rank() -> None:
    zone = explain.king_zone(chess.Board("R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1"))
    assert zone["king"] == "g8"
    assert sorted(zone["blocked"]) == ["f7", "g7", "h7"]
    assert sorted(zone["danger"]) == ["f8", "h8"]
    assert zone["escape"] == []


def test_start_clock() -> None:
    assert explain.start_clock("600") == 600
    assert explain.start_clock("180+2") == 180
    assert explain.start_clock("1/86400") is None
