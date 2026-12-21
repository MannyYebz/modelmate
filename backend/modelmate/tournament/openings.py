"""A small set of balanced opening positions for paired-opening experiments.

Positions are generated from SAN move sequences at import time, so they are always legal.
Each opening is played twice in a paired tournament, once with each color assignment,
to cancel out opening bias.
"""

from __future__ import annotations

import chess

OPENING_LINES: dict[str, str] = {
    "Ruy Lopez": "e4 e5 Nf3 Nc6 Bb5 a6",
    "Italian Game": "e4 e5 Nf3 Nc6 Bc4 Bc5",
    "Sicilian Najdorf": "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6",
    "French Defence": "e4 e6 d4 d5 Nc3 Nf6",
    "Caro-Kann": "e4 c6 d4 d5 Nc3 dxe4 Nxe4 Bf5",
    "Queen's Gambit Declined": "d4 d5 c4 e6 Nc3 Nf6",
    "Slav Defence": "d4 d5 c4 c6 Nf3 Nf6",
    "King's Indian": "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6",
    "Nimzo-Indian": "d4 Nf6 c4 e6 Nc3 Bb4",
    "English Opening": "c4 e5 Nc3 Nf6 Nf3 Nc6",
}


def opening_fen(line: str) -> str:
    board = chess.Board()
    for san in line.split():
        board.push_san(san)
    return board.fen()


OPENINGS: dict[str, str] = {name: opening_fen(line) for name, line in OPENING_LINES.items()}
