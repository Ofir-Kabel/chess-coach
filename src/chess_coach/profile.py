"""Long-term player profile: accuracy trends and recurring weaknesses across analysed games."""

import json
import sqlite3
from collections import defaultdict

from . import explain, pgn, review

BAD = explain.BAD
PHASES = ("opening", "middlegame", "endgame")
FAMILY_END = {"Opening", "Defense", "Attack", "Game", "Gambit", "System"}

# what to practise for each weakness, at beginner level
DRILLS = {
    "allowed_mate": "Before every move, list every check your opponent has. Do mate-in-1 and "
    "mate-in-2 puzzles to learn the common patterns (back rank, queen + bishop).",
    "missed_mate": "Start every move by looking at your own checks. Daily mate-in-1/2 puzzles "
    "train this fast.",
    "hanging_piece": "Do a 'blunder check' before you release the piece: can the piece I moved be "
    "taken? Did I stop guarding something? Play slower games (15+10) while building the habit.",
    "missed_threat": "After every opponent move, ask 'what does that move attack?' before "
    "thinking about your own plan.",
    "allowed_fork": "Learn knight-fork patterns: two pieces a knight's jump apart (or king + "
    "piece) are in danger. Puzzles tagged 'fork'.",
    "missed_fork": "Look for moves that attack two things at once, especially with knights and "
    "queens. Puzzles tagged 'fork' and 'double attack'.",
    "missed_capture": "On every move, scan the board for enemy pieces that are undefended. "
    "Taking free material is the fastest way to win at your level.",
    "lost_material": "Before trades, count attackers and defenders on the square and play the "
    "sequence to the end in your head.",
    "king_safety": "Castle in the first 10 moves and avoid pushing the pawns in front of your "
    "castled king.",
    "development": "In the first 10 moves: knights and bishops out, one central pawn move each, "
    "castle. No queen trips and no moving the same piece twice.",
    "endgame": "Learn the basic endgames: king + queen vs king, king + rook vs king, and king "
    "and pawn vs king (opposition).",
    "positional": "When there is no tactic, improve your least active piece and put rooks on "
    "open files.",
}


def opening_name(eco_url: str) -> str:
    """'https://www.chess.com/openings/Queens-Pawn-Opening-Chigorin-Variation-2...Nf6' -> family."""
    if not eco_url:
        return "Unknown"
    words = []
    for w in eco_url.rstrip("/").rsplit("/", 1)[-1].split("-"):
        if any(ch.isdigit() for ch in w) or w == "Variation":
            break
        words.append(w)
        if w in FAMILY_END:
            break
    return " ".join(words) or "Unknown"


def game_review(row: sqlite3.Row | dict, positions: list[dict]) -> dict:
    parsed = pgn.moves(row["pgn"])
    rv = review.build(parsed["start_fen"], parsed["moves"], positions)
    return explain.annotate(rv, row["my_color"], explain.start_clock(row["time_control"]))


def build(conn: sqlite3.Connection, limit: int = 200) -> dict:
    rows = conn.execute(
        "SELECT g.*, a.positions FROM games g JOIN analysis a ON a.uuid = g.uuid "
        "ORDER BY g.end_time DESC LIMIT ?",
        (limit,),
    ).fetchall()
    games = []
    phase_acc: dict[str, list[float]] = defaultdict(list)
    class_counts: dict[str, int] = defaultdict(int)
    tags: dict[str, dict] = {}
    bad_total = bad_pressure = 0
    for row in rows:
        rv = game_review(row, json.loads(row["positions"]))
        me = row["my_color"]
        games.append(
            {
                "uuid": row["uuid"],
                "end_time": row["end_time"],
                "accuracy": rv["summary"][me]["accuracy"],
                "outcome": row["outcome"],
                "opponent": row["opponent"],
                "my_rating": row["my_rating"],
            }
        )
        for m in rv["moves"]:
            if m["color"] != me:
                continue
            ex = m["explain"]
            phase_acc[ex["phase"]].append(m["accuracy"])
            class_counts[m["cls"]] += 1
            if m["cls"] not in BAD:
                continue
            bad_total += 1
            bad_pressure += ex["time_pressure"]
            if not ex["tags"]:
                continue
            tag = ex["tags"][0]  # primary weakness of this move
            t = tags.setdefault(
                tag, {"tag": tag, "count": 0, "cost": 0.0, "games": set(), "examples": []}
            )
            t["count"] += 1
            t["cost"] += m["drop"]
            t["games"].add(row["uuid"])
            if len(t["examples"]) < 4 and m["cls"] in ("mistake", "blunder", "miss"):
                t["examples"].append(
                    {
                        "uuid": row["uuid"],
                        "ply": m["ply"],
                        "san": m["san"],
                        "cls": m["cls"],
                        "text": (ex["reasons"] or [ex["best_reason"] or ""])[0],
                    }
                )

    n = len(games)
    weaknesses = []
    for t in sorted(tags.values(), key=lambda t: -t["cost"]):
        name, text = explain.PRINCIPLES[t["tag"]]
        weaknesses.append(
            {
                "tag": t["tag"],
                "name": name,
                "principle": text,
                "drill": DRILLS[t["tag"]],
                "count": t["count"],
                "per_game": round(t["count"] / n, 2) if n else 0,
                "games_pct": round(100 * len(t["games"]) / n) if n else 0,
                "cost": round(t["cost"]),
                "examples": t["examples"],
            }
        )
    accs = [g["accuracy"] for g in games if g["accuracy"] is not None]
    return {
        "games_analyzed": n,
        "avg_accuracy": round(sum(accs) / len(accs), 1) if accs else None,
        "trend": sorted(games, key=lambda g: g["end_time"]),
        "phase_accuracy": {
            p: round(sum(v) / len(v), 1) if (v := phase_acc.get(p)) else None for p in PHASES
        },
        "per_game": {c: round(class_counts[c] / n, 2) if n else 0 for c in review.CLASSES},
        "time_pressure_pct": round(100 * bad_pressure / bad_total) if bad_total else 0,
        "weaknesses": weaknesses,
        "openings": openings(conn),
        "rating": rating_history(conn),
    }


def openings(conn: sqlite3.Connection, top: int = 6) -> list[dict]:
    stats: dict[tuple[str, str], dict] = {}
    for row in conn.execute("SELECT eco_url, my_color, outcome FROM games"):
        key = (opening_name(row["eco_url"]), row["my_color"])
        s = stats.setdefault(
            key, {"name": key[0], "color": key[1], "games": 0, "win": 0, "draw": 0}
        )
        s["games"] += 1
        s["win"] += row["outcome"] == "win"
        s["draw"] += row["outcome"] == "draw"
    out = sorted(stats.values(), key=lambda s: -s["games"])[:top]
    for s in out:
        s["score_pct"] = round(100 * (s["win"] + 0.5 * s["draw"]) / s["games"])
    return out


def rating_history(conn: sqlite3.Connection) -> dict:
    """Last rating of each day, for the most common time class."""
    row = conn.execute(
        "SELECT time_class FROM games GROUP BY time_class ORDER BY COUNT(*) DESC LIMIT 1"
    ).fetchone()
    if row is None:
        return {"time_class": None, "points": []}
    by_day: dict[str, dict] = {}
    for g in conn.execute(
        "SELECT end_time, my_rating, date(end_time, 'unixepoch') AS day FROM games "
        "WHERE time_class = ? AND rated = 1 ORDER BY end_time",
        (row["time_class"],),
    ):
        by_day[g["day"]] = {"end_time": g["end_time"], "rating": g["my_rating"], "day": g["day"]}
    return {"time_class": row["time_class"], "points": list(by_day.values())}
