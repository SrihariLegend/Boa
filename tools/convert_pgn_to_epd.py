#!/usr/bin/env python3
"""
Convert PGN files (Leela, CCRL, TCEC, or any standard PGN) to Boa's
quiet-labeled EPD dataset format for Texel tuning.

Output format: <FEN> [<result>]
  result = 1.0 (White win), 0.5 (draw), 0.0 (Black win)

Only quiet positions are saved: side to move is not in check, and the
last move was not a capture.  This avoids noisy tactical positions
where the static eval cannot reflect the true outcome.

Usage:
  python3 tools/convert_pgn_to_epd.py <input.pgn> [input2.pgn ...] \\
      --output dataset.epd --max-positions 500000 --min-ply 10 --workers 8
"""

import argparse
import multiprocessing as mp
import os
import sys
import time

try:
    import chess
    import chess.pgn
except ImportError:
    print("ERROR: python-chess is required.  Install with: pip install python-chess")
    sys.exit(1)


def is_quiet(board: chess.Board) -> bool:
    """A position is quiet if the side to move is not in check and the last
    move (if any) was not a capture."""
    if board.is_check():
        return False
    if board.move_stack:
        last = board.move_stack[-1]
        if board.is_capture(last):
            return False
    return True


def play_game(args: tuple) -> tuple:
    """Process one game from a string.  Returns (list_of_epd_lines, game_count)."""
    game_str, min_ply, max_per_game = args
    lines = []
    try:
        game = chess.pgn.read_game(iter([game_str]))
        if game is None:
            return ([], 0)
    except Exception:
        return ([], 0)

    board = game.board()
    result = game.headers.get("Result", "*")
    if result == "1-0":
        score = "1.0"
    elif result == "0-1":
        score = "0.0"
    elif result == "1/2-1/2":
        score = "0.5"
    else:
        return ([], 0)  # unknown result, skip

    count = 0
    for move in game.mainline_moves():
        board.push(move)
        ply = board.ply()
        if ply < min_ply:
            continue
        if is_quiet(board):
            lines.append(f"{board.fen()} [{score}]")
            count += 1
            if max_per_game > 0 and count >= max_per_game:
                break

    return (lines, 1)


def iter_games(pgn_paths):
    """Generator that yields one game string at a time from one or more PGN files."""
    for path in pgn_paths:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            game_lines = []
            for line in f:
                if line.startswith("[Event ") and game_lines:
                    yield "".join(game_lines)
                    game_lines = []
                game_lines.append(line)
            if game_lines:
                yield "".join(game_lines)


def iter_games_lean(pgn_paths):
    """Generator that yields game strings, skipping the large interleaved chunks
    found in Lc0's PGN dumps (many [Event "..."] headers in one file)."""
    for path in pgn_paths:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            game = []
            for line in f:
                if line.startswith("[Event ") and game:
                    yield "".join(game)
                    game = []
                game.append(line)
            if game:
                yield "".join(game)


def main():
    parser = argparse.ArgumentParser(
        description="Convert PGN files to quiet-labeled EPD for Texel tuning"
    )
    parser.add_argument(
        "inputs", nargs="+", help="One or more PGN files to convert"
    )
    parser.add_argument(
        "--output", "-o", default="dataset.epd", help="Output EPD file (default: dataset.epd)"
    )
    parser.add_argument(
        "--max-positions", "-n", type=int, default=1_000_000,
        help="Maximum total positions to extract (default: 1,000,000)"
    )
    parser.add_argument(
        "--max-per-game", type=int, default=0,
        help="Max positions per game (0 = unlimited)"
    )
    parser.add_argument(
        "--min-ply", type=int, default=10,
        help="Minimum ply (half-moves) before recording positions (default: 10)"
    )
    parser.add_argument(
        "--workers", "-w", type=int, default=None,
        help="Number of worker processes (default: cpu_count)"
    )
    args = parser.parse_args()

    workers = args.workers or min(mp.cpu_count(), 16)

    print(f"Inputs:       {len(args.inputs)} file(s)")
    print(f"Output:       {args.output}")
    print(f"Max positions: {args.max_positions:,}")
    print(f"Min ply:       {args.min_ply}")
    print(f"Workers:      {workers}")
    print()

    # Count games for progress reporting
    print("Counting games...", end=" ", flush=True)
    total_games = sum(1 for _ in iter_games_lean(args.inputs))
    print(f"{total_games:,} games found")

    print("Extracting quiet positions...", flush=True)
    t0 = time.time()

    total_positions = 0
    games_processed = 0

    with open(args.output, "w") as out:
        with mp.Pool(processes=workers) as pool:
            # Feed games to worker pool
            tasks = (
                (g, args.min_ply, args.max_per_game)
                for g in iter_games_lean(args.inputs)
            )
            for lines, ngames in pool.imap_unordered(play_game, tasks, chunksize=100):
                for line in lines:
                    out.write(line + "\n")
                total_positions += len(lines)
                games_processed += ngames

                pct = min(100.0, 100.0 * total_positions / args.max_positions)
                print(
                    f"\r  Games: {games_processed:,}/{total_games}  "
                    f"Positions: {total_positions:,}/{args.max_positions:,}  "
                    f"({pct:.0f}%)",
                    end="", flush=True,
                )

                if total_positions >= args.max_positions:
                    pool.terminate()
                    break

    elapsed = time.time() - t0
    rate = total_positions / elapsed if elapsed > 0 else 0
    print(f"\n\nDone!  {total_positions:,} positions in {elapsed:.0f}s "
          f"({rate:,.0f} pos/s)")
    print(f"Saved to {args.output}")


if __name__ == "__main__":
    main()
