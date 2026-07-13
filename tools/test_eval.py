import subprocess
import os

res = subprocess.run(["./target/release/boa", "eval-dataset", "train.epd"], capture_output=True, text=True)
print(res.stdout)
