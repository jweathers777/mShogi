"""Extract only mainline opening coordinates from a verified standard-game archive."""

import argparse
import gzip
import io
from pathlib import Path
import subprocess

from tools.experiments.core import digest, encode, file_hash


def coordinates(archive, expected, limit):
    import chess.pgn  # The optional project research parser (chess 1.11.2).

    if file_hash(archive) != expected:
        raise ValueError("published archive checksum mismatch")
    # Rank by the archival game ordinal before parsing moves or reading any result.
    # A full game is not retained and metadata never enter the exported opening pool.
    selected = []
    with subprocess.Popen(
        ["zstd", "-dc", archive], stdout=subprocess.PIPE, text=True
    ) as proc:
        for index, line in enumerate(
            row for row in proc.stdout if row.startswith("1.")
        ):
            selected.append((digest(encode([expected, index])), line))
        if proc.wait() != 0:
            raise ValueError("incomplete compressed PGN")
    moves = set()
    for _, text in sorted(selected)[:limit]:
        game = chess.pgn.read_game(io.StringIO(text))
        if game is None or game.errors:
            continue
        line = tuple(m.uci() for m in game.mainline_moves())[:16]
        if len(line) == 16:
            moves.add(line)
    return dict(
        archive_sha256=expected,
        rated_games=len(selected),
        sample=min(limit, len(selected)),
        parser="chess-1.11.2",
        moves=sorted(moves),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("output", type=Path)
    parser.add_argument("--sample", type=int, default=8192)
    args = parser.parse_args()
    result = coordinates(args.archive, args.sha256, args.sample)
    data = gzip.compress(encode(result), mtime=0)
    args.output.write_bytes(data)
    print(len(result["moves"]), result["rated_games"], digest(data))


if __name__ == "__main__":
    main()
