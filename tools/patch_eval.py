import re

with open("src/tuner/eval.rs", "r") as f:
    text = f.read()

# Let's drop it to something safer, 50 was perhaps too aggressive
text = text.replace("let a_base = 50.0; // Boosted learning rate", "let a_base = 15.0; // Safer boosted learning rate")

with open("src/tuner/eval.rs", "w") as f:
    f.write(text)
