import subprocess
import re

p = subprocess.Popen(["./target/release/boa"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
p.stdin.write("uci\n")
p.stdin.write("position fen rnbqkb1r/pp2pppp/3p1n2/8/3pP3/2N2N2/PPP2PPP/R1BQKB1R b KQkq - 0 5\n")
# Simulate hyperbullet clock: 9 seconds left, 0.1 inc
p.stdin.write("go wtime 9000 btime 9000 winc 100 binc 100\n")
p.stdin.flush()

for line in p.stdout:
    line = line.strip()
    if line.startswith("info depth"):
        print(line)
    if line.startswith("bestmove"):
        print("Boa chose: " + line)
        break
p.terminate()
