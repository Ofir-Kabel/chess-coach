"""Turn a PGN into a flat list of positions the board UI can step through."""

import io

import chess
import chess.pgn


def parse(pgn_text: str) -> chess.pgn.Game:
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    if game is None:
        raise ValueError("Could not parse PGN")
    if game.errors:
        raise ValueError(f"PGN has errors: {game.errors[0]}")
    return game


def moves(pgn_text: str) -> dict:
    game = parse(pgn_text)
    board = game.board()
    out = []
    for ply, node in enumerate(game.mainline(), start=1):
        move = node.move
        color = "white" if board.turn == chess.WHITE else "black"
        san = board.san(move)
        board.push(move)
        out.append(
            {
                "ply": ply,
                "color": color,
                "san": san,
                "uci": move.uci(),
                "from": chess.square_name(move.from_square),
                "to": chess.square_name(move.to_square),
                "fen": board.fen(),
                "check": board.is_check(),
                "clock": node.clock(),
            }
        )
    return {
        "start_fen": game.board().fen(),
        "headers": dict(game.headers),
        "moves": out,
    }
