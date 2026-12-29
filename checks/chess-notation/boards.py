"""Render two replayed FENs using text characters, not a downloaded piece set."""

import json
import sys

cases = json.load(sys.stdin)["cases"]
print(
    '<svg xmlns="http://www.w3.org/2000/svg" width="940" height="526" '
    'viewBox="0 0 940 526" role="img">'
)
print("<title>Black to move. From e8 to d7 in two games.</title>")
print(
    "<desc>Game 2: e8 holds a white rook. Game 4: e8 holds a black bishop. "
    "White is at the bottom.</desc>"
)
print('<rect width="940" height="526" fill="#152639" rx="14"/>')
print('<g fill="#f8fafc" font-family="sans-serif" text-anchor="middle">')
for left, key, number in [(38, "f2-27", 2), (506, "f4-39", 4)]:
    position = cases[key]
    placement, side, *_ = position["fen"].split()
    assert side == "b"
    title = f"Game {number} · after {position['after']}"
    legal = position["legal"].get("e8d7")
    result = f"e8d7: legal ({legal})" if legal else "e8d7: illegal"
    print(f'<g transform="translate({left} 0)">')
    print(f'<text x="200" y="33" font-size="21" font-weight="bold">{title}</text>')
    print(f'<text x="200" y="59" font-size="19">Black to move · {result}</text>')
    for row, rank in enumerate(placement.split("/")):
        pieces = "".join(" " * int(p) if p.isdigit() else p for p in rank)
        assert len(pieces) == 8
        y = 78 + row * 50
        print(f'<text x="-15" y="{y + 30}" font-size="15">{8 - row}</text>')
        for col, piece in enumerate(pieces):
            x = col * 50
            file = "abcdefgh"[col]
            sq = file + str(8 - row)
            fill = {"e8": "#f8be57", "d7": "#47ccac"}.get(
                sq, ("#ecf0ec", "#8aa5b3")[(row + col) % 2]
            )
            print(f'<rect x="{x}" y="{y}" width="50" height="50" fill="{fill}"/>')
            if piece != " ":
                glyph = 0x265A + "kqrbnp".index(piece.lower())
                ink = "white" if piece.isupper() else "#101828"
                print(
                    f'<text x="{x + 25}" y="{y + 39}" '
                    'font-family="DejaVu Sans, Apple Symbols, Segoe UI Symbol, serif" '
                    f'font-size="42" fill="{ink}" stroke="#101828" stroke-width="1.2">'
                    f"&#{glyph};</text>"
                )
            if row == 7:
                print(f'<text x="{x + 25}" y="501" font-size="15">{file}</text>')
    print("</g>")
print("</g></svg>")
