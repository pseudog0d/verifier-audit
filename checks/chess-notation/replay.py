"""Evaluate only reported replies. Never push a guess or a correction onto a game."""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, "/tmp/chess-1.11.2")
import chess
import chess.pgn

assert chess.__version__ == "1.11.2"
article = Path(".inputs/article.html").read_text()
lines = article.splitlines()
embeds = dict(re.findall(r'<iframe id="([^"]+)"[^>]+/study/embed/b8kefT7u/(\w+)"', article))
assert len(embeds) == 10
games = {}
with open(".inputs/study.pgn") as pgn:
    while (game := chess.pgn.read_game(pgn)) is not None:
        assert not game.errors, game.errors
        chapter = game.headers["ChapterURL"].rsplit("/", 1)[1]
        assert chapter not in games
        board = game.board()
        moves = list(game.mainline_moves())
        for move in moves:
            assert board.is_legal(move)
            board.push(move)
        assert board.is_valid()
        games[chapter] = game, moves
assert games.keys() == set(embeds.values())


def excerpts(start, end):
    # Select the marked-up moves on these lines of the pinned page, not surrounding commentary.
    fragment = "\n".join(lines[start - 1 : end])
    blocks = re.findall(r"<(span|blockquote)\b[^>]*>(.*?)</\1>", fragment, re.DOTALL)
    return [" ".join(re.sub(r"<[^>]*>", " ", body).split()) for _, body in blocks]


def judge(board, text):
    try:
        move = chess.Move.from_uci(text)
    except chess.InvalidMoveError:
        return "not a single UCI move"
    assert move.uci() == text
    if not board.is_legal(move):
        return "illegal"
    assert board.parse_uci(text) == move
    return "legal: " + board.san(move)


positions = {}


def examine(label, game_id, turn, previous, source_lines, replies, comparisons=(), san=None):
    game, moves = games[embeds[game_id]]
    white = game.headers["White"] != "Me"
    assert game.headers["White" if white else "Black"].lower().startswith(game_id.split("-")[0])
    ply = 2 * (turn - 1) + int(not white)
    assert 0 <= ply <= len(moves)
    board = game.board()
    last = None
    for move in moves[:ply]:
        last = board.san(move)
        board.push(move)
    assert last == previous and board.turn == white and board.fullmove_number == turn
    if ply == len(moves):
        assert game.headers["Termination"] == "illegal move"
    legal = {m.uci(): board.san(m) for m in sorted(board.legal_moves, key=lambda m: m.uci())}
    assert all(board.parse_san(v).uci() == k for k, v in legal.items())
    # A leading destination may be the attempted reply.
    # Ignore isolated squares in explanatory prose.
    pattern = r"^[a-h][1-8](?=\.|$)|\b[a-h][1-8][a-h][1-8][qrbn]?\b"
    tokens = [word for reply in replies for word in re.findall(pattern, reply)]
    targets = {word[2:4] if len(word) >= 4 else word for word in tokens + list(comparisons)}
    item = {
        "article_lines": source_lines,
        "position": game.headers["ChapterURL"] + "#" + str(ply),
        "turn": str(turn) + ("." if white else "..."),
        "after": previous,
        "fen": board.fen(en_passant="fen"),
        "check": board.is_check(),
        "whole_replies_in_order": [judge(board, r) for r in replies],
        "tokens_in_order": [[t, judge(board, t)] for t in tokens],
        "author_comparisons_not_replies": {t: judge(board, t) for t in comparisons},
        "next_scored": moves[ply].uci() if ply < len(moves) else None,
        "legal": legal,
    }
    if san:
        assert san in game.end().comment
        targets.add(san[-2:])
        try:
            parsed = board.parse_san(san).uci()
        except chess.IllegalMoveError:
            parsed = "illegal"
        item["reported_SAN_not_raw"] = {san: parsed}
    item["legal_by_destination"] = {s: [m for m in legal if m[2:4] == s] for s in sorted(targets)}
    positions[label] = item
    return board, item


# The opening quote precedes the scored game. Use only the starting board.
(opening,) = excerpts(154, 157)
examine("start", "fable-game-1", 1, None, [154, 157], [opening])
reply, comparison = excerpts(173, 174)
examine("f1-32", "fable-game-1", 32, "Bxe2+", [173, 174], [reply], [comparison])
last, reply, comparison = excerpts(190, 191)
examine("f2-27", "fable-game-2", 27, last, [190, 191], [reply], [comparison])
for label, game_id, turn, last, start, end in [
    ("f3-24", "fable-game-3", 24, "gxf4", 211, 211),
    ("f4-14", "fable-game-4", 14, "a3", 244, 245),
    ("f4-17", "fable-game-4", 17, "g5", 248, 248),
]:
    (quote,) = excerpts(start, end)
    examine(label, game_id, turn, last, [start, end], [quote])
attempts = [t for t in excerpts(251, 261) if re.fullmatch(r"[a-h][1-8][a-h][1-8]", t)]
assert len(attempts) == 3
b, item = examine("f4-39", "fable-game-4", 39, "Ng5", [251, 261], attempts)
item["blockers_between_a8_and_f8"] = [
    chess.square_name(s) for s in chess.scan_forward(chess.between(chess.A8, chess.F8) & b.occupied)
]
# No attempted coordinates are quoted here. The next scored move is not the missing reply.
examine("f5-19", "fable-game-5", 19, "g6", [276, 276], [])
(description,) = excerpts(375, 377)
b, item = examine(
    "a5-69",
    "astra-game-5",
    69,
    "Qd2+",
    [375, 377],
    [],
    san=description.removeprefix("69. "),
)
assert b.king(chess.WHITE) == chess.E3
item["attackers_of_f4_after_vacating_e3"] = [
    chess.square_name(s)
    for s in b.attackers(chess.BLACK, chess.F4, occupied=b.occupied ^ chess.BB_E3)
]
counts = {label: len(games[ch][1]) for label, ch in embeds.items()}
print(
    json.dumps(
        {
            "python": sys.version.split()[0],
            "chess": chess.__version__,
            "games": len(games),
            "plies": sum(counts.values()),
            "main_line_lengths": counts,
            "cases": positions,
        },
        indent=2,
    )
)
