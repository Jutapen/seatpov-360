"""Denah studio (sama dengan prototype 3D). Baris J terdekat layar, tanpa baris I.
Baris B-J nomor 3-17, baris A nomor 1-18: total 138 kursi.
BLOCKED = kursi yang tidak dijual (asumsi: kursi rusak/teknis), selalu abu-abu di semua jam tayang."""
ROWS = ["J", "H", "G", "F", "E", "D", "C", "B", "A"]
BLOCKED = frozenset({"B9", "B10", "C10", "C11", "C12"})


def row_cols(row: str) -> range:
    return range(1, 19) if row == "A" else range(3, 18)


ALL_SEATS = frozenset(f"{r}{c}" for r in ROWS for c in row_cols(r))
SELLABLE = sorted(ALL_SEATS - BLOCKED)


def normalize(seat: str) -> str:
    return seat.strip().upper()
