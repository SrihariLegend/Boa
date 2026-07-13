#!/usr/bin/env python3
"""
Boa Dataset Generator (Multi-Core Edition).
Rapidly plays Boa against itself from `tools/openings.epd` using python-chess.
Uses Python's multiprocessing to spawn 22 simultaneous engine instances, 
drastically cutting generation time from hours to minutes.
"""

import sys
import chess
import chess.engine
import random
import multiprocessing as mp

ENGINE_PATH = "./target/release/boa"
OPENINGS_PATH = "tools/openings.epd"
OUTPUT_PATH = "dataset.epd"
CORES = 22  # Using 22 out of 24 cores to leave 2 for the OS

# Global variable for each worker process to hold its own engine instance
worker_engine = None

def init_worker():
    """Initializer for each process in the pool to start its own Boa instance."""
    global worker_engine
    worker_engine = chess.engine.SimpleEngine.popen_uci(ENGINE_PATH)

def play_game(opening_fen):
    """Worker task: plays a single game and returns a list of quiet FENs + results."""
    global worker_engine
    board = chess.Board(opening_fen)
    fens_in_game = []
    
    # Rapid time control to get diverse tactical and positional games quickly
    limit = chess.engine.Limit(depth=5)
    
    while not board.is_game_over(claim_draw=True):
        is_quiet = True
        if board.is_check():
            is_quiet = False
        if len(board.move_stack) > 0:
            last_move = board.move_stack[-1]
            if board.is_capture(last_move):
                is_quiet = False
                
        if is_quiet:
            fens_in_game.append(board.fen())
            
        result = worker_engine.play(board, limit)
        if result.move is None:
            break
        board.push(result.move)
        
    res_str = board.result(claim_draw=True)
    if res_str == "1-0":
        score = "1.0"
    elif res_str == "0-1":
        score = "0.0"
    else:
        score = "0.5"
        
    return [f"{f} [{score}]" for f in fens_in_game]

def generate_tasks(openings):
    """Infinite generator of starting positions to feed the worker pool."""
    while True:
        yield random.choice(openings)

def main():
    target_positions = int(sys.argv[1]) if len(sys.argv) > 1 else 100000
    
    print(f"Generating ~{target_positions} positions using {CORES} cores...")
    try:
        with open(OPENINGS_PATH, "r") as f:
            openings = [line.split(';')[0].strip() for line in f if line.strip()]
    except FileNotFoundError:
        openings = [chess.STARTING_FEN]
    
    total_positions = 0
    games_played = 0
    
    with open(OUTPUT_PATH, "w") as out:
        # Spawn 22 isolated engine instances
        with mp.Pool(processes=CORES, initializer=init_worker) as pool:
            try:
                # `imap_unordered` keeps the 22 cores constantly fed with games
                for lines in pool.imap_unordered(play_game, generate_tasks(openings)):
                    for line in lines:
                        out.write(line + "\n")
                    total_positions += len(lines)
                    games_played += 1
                    print(f"Played {games_played} games... Generated {total_positions}/{target_positions} positions", end='\r')
                    
                    if total_positions >= target_positions:
                        break
            except KeyboardInterrupt:
                print("\nInterrupted by user. Shutting down engines...")
            finally:
                pool.terminate()
                pool.join()
                
    print(f"\nDone! Saved to {OUTPUT_PATH}")

if __name__ == "__main__":
    main()
