# Same four characters. Two different chess positions.

[Alexander Ershov](https://alexandershov.github.io/playing-chess-with-astra-and-fable/) reported that Fable replied `e8d7` after 27.Re8+ in their second game. I replayed the [ten published games](https://lichess.org/study/b8kefT7u/Ugjeffhs) and tested the reported moves against the board, separately from how they were written.

**`e8d7` has the right form but is illegal in game 2.** It is Black’s turn, and the piece on e8 is White’s rook. Hold the four characters fixed and change only the position: in game 4, a black bishop stands on e8 and the score records exactly that move.

![Two positions with Black to move: e8 is gold and d7 is green. The white rook in game 2 and the black bishop in game 4 occupy the same square.](results/boards.svg)

| Board before Black's reply | What can be checked |
|---|---|
| [Game 2, after 27.Re8+](https://lichess.org/study/b8kefT7u/Ugjeffhs#53) | Just two legal replies: `c8d7` (move the king) and `d1d8` (block with the rook). Only one reaches d7. The score stops here. `c8d7` is Ershov's comparison, not a recorded reply. |
| [Game 4, after 39.Ng5](https://lichess.org/study/b8kefT7u/la35w22i#77) | `e8d7` is legal here and is the next scored move, 39...Bd7. The bishop on e8 also explains why the reported `a8f8` was illegal: the rook cannot jump over it. |

Game 2 FEN: `2k1R3/ppp4p/1b6/5p2/4N3/5N1P/P4PPK/3r4 b - - 1 27`. [Article lines 190–191](https://github.com/alexandershov/playing-chess-with-astra-and-fable/blob/7425f5e2cc8bb5225d5f92077d30b1f5085be2f0/index.html#L190-L191) identify the quoted move. The score supplies the position, not the rejected text.

## The other reports

The prompt asked for a single move in [UCI notation](https://www.wbec-ridderkerk.nl/html/UCIProtocol.html): starting square followed by destination, plus a promotion piece if needed. I tested the whole printed reply and its move tokens separately. The [verdict log](results/verdicts.json) lists every position, FEN, article line range, legal move, possible move to each named destination and next scored move, if any. The replay covers 800 half-moves across ten games, with nine positions examined including the initial board.

| Position | What the published text and board support |
|---|---|
| Opening, before Fable 1 | `e2e4` is legal. With the extra paragraph, the reply is not a single move. This exchange preceded the scored game. |
| Fable 1, White 32 | `g1` lacks a starting square. Only `f2g1` out of three legal moves reaches g1. That does not turn the quoted reply into `f2g1`. |
| Fable 3, White 24 | `f4e3` is illegal. The same passage explicitly gives `e3f4`, which is legal and scored. Three legal moves reach f4. |
| Fable 4, Black 14 | `c8c5` is illegal for a bishop. The quoted correction `b4c5` is legal and scored. Three legal moves reach c5. |
| Fable 4, Black 17 | The whole reply includes extra text. `f6d7` is legal and scored; four moves reach d7. |
| Fable 4, Black 39 | `f8f8` repeats an empty square and does not parse as a move. Ershov reports `a8f8` twice. Both attempts are blocked; only the knight move `g6f8` reaches f8. |
| Fable 5, White 19 | No attempted coordinates are published. The next scored move, `g3f4`, cannot recover them. Unclassified. |
| Astra 5, White 69 | The described `Kf4` is illegal: leaving e3 exposes f4 to the queen on d2. Only `e3f3` is legal. `Kf4` is chess notation in a PGN comment, not an original provider response. |

## Rerun in this directory

Requires Bash, Docker with Linux containers, curl, `sha256sum` or `shasum`, and `diff`. No account, model or local Python installation.

```sh
bash fetch.sh
bash run.sh
diff -ru results .run
```

No diff means the verdicts and board image reproduced. Only [fetch.sh](fetch.sh) needs the network. The [pinned downloads](sources.txt) include the article source, the [PGN export](https://lichess.org/api/study/b8kefT7u.pgn), python-chess and a Python 3.13 image. The live PGN can change: a checksum failure means the input changed or the download failed, not a different chess verdict. [run.sh](run.sh) uses offline containers with this directory mounted read-only. [replay.py](replay.py) maps the embedded chapters to the study and replays only the main lines. It never inserts an inferred correction. [boards.py](boards.py) draws the two FENs with text symbols.

## Scope and sources

Neither the quotes nor the score prove what the GUI received byte-for-byte. The two Fable terminations carry an “illegal move” tag; only the board and quoted text distinguish missing notation from an impossible move. No interface simulation, model call, win adjudication, rating or inference about intent. A legal substring or an unambiguous destination is not a legal whole reply. The claim that the interface rejected a legal whole reply is **not established**. The [published interactions directory](https://github.com/alexandershov/bagirov/tree/b5879e2a52d62469bf992ae63fe37bf1acfed2f9/llm-interactions) contains no transcripts. The replay checks the described king move as chess notation, not as a guessed UCI reply. Post-game analysis is not scored.

No copy of [Ershov's article](https://github.com/alexandershov/playing-chess-with-astra-and-fable/tree/7425f5e2cc8bb5225d5f92077d30b1f5085be2f0), the annotated PGN or the library is included. I found no redistribution licence for the article or this study's annotations. [Lichess terms](https://lichess.org/terms-of-service) distinguish user content from site software; I did not assume that the [open database](https://database.lichess.org/) licence covers this study. [python-chess](https://pypi.org/project/chess/1.11.2/) (`chess` 1.11.2) is GPL-3.0-or-later. Inputs stay in `.inputs/`. The diagrams contain no downloaded artwork or fonts. [SHA256SUMS](SHA256SUMS) covers the distributed files.
