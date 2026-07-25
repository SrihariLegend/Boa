import subprocess

p = subprocess.Popen(["./target/release/boa"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
p.stdin.write("uci\n")
p.stdin.write("position fen r1bq1rk1/pp2ppbp/2np1np1/8/3NP3/2N1B3/PPPQBPPP/R4RK1 w - - 4 10\n")
p.stdin.write("go depth 14\n")
p.stdin.flush()

for line in p.stdout:
    line = line.strip()
    if line.startswith("bestmove"):
        print("Midgame choice: " + line)
        break
p.terminate()
