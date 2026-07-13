import sys, random, subprocess
from tune_eval import *

dataset = "train.epd"
base_content = read_constants()
params = extract_parameters(base_content, "PAWN")

c_base = 2.0
ck = c_base / (1 ** 0.101)

deltas = []
for p in params: deltas.append([1 for _ in p["values"]]) # Just +1 to all for a test

current_vals = [list(p["values"]) for p in params]
plus_vals = [[current_vals[i][j] + ck * deltas[i][j] for j in range(len(v))] for i, v in enumerate(current_vals)]
write_constants(inject_parameters(base_content, params, plus_vals))
compile_engine()
mse_plus = run_eval(dataset)
print("MSE Plus:", mse_plus)

minus_vals = [[current_vals[i][j] - ck * deltas[i][j] for j in range(len(v))] for i, v in enumerate(current_vals)]
write_constants(inject_parameters(base_content, params, minus_vals))
compile_engine()
mse_minus = run_eval(dataset)
print("MSE Minus:", mse_minus)

print("MSE Diff:", mse_plus - mse_minus)
