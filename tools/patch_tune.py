import re

with open("tools/tune_eval_ethereal.py", "r") as f:
    text = f.read()

replacement = """def enforce_domain_knowledge(val, key):
    if "PENALTY" in key: val = min(0.0, val)
    elif "BONUS" in key or "WEIGHT" in key: val = max(0.0, val)
    elif "DIVISOR" in key: val = max(1.0, val)
    elif "REDUCTION" in key: val = max(0.0, val)
    if "KS_" in key and "REDUCTION" not in key:
        if "OPEN_FILE" in key or "SHELTER" in key or "CHECK" in key: val = max(0.0, val)
    if any(x in key for x in ["ISOLATED_PAWN", "BACKWARD_PAWN", "DOUBLED_PAWN"]): val = min(0.0, val)
    return int(round(val))"""

text = re.sub(r"def enforce_domain_knowledge\(val, key\):[\s\S]*?return int\(round\(val\)\)", replacement, text)

with open("tools/tune_eval_ethereal.py", "w") as f:
    f.write(text)
