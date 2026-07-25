import re

with open("src/eval/king.rs", "r") as f:
    text = f.read()

# Replace the single check weights with safe/unsafe separation
replacement1 = """
        let safe_check_weights = [
            p.KS_SAFE_CHECK_KNIGHT,
            p.KS_SAFE_CHECK_BISHOP,
            p.KS_SAFE_CHECK_ROOK,
            p.KS_SAFE_CHECK_QUEEN,
        ];
        let unsafe_check_weights = [
            p.KS_UNSAFE_CHECK_KNIGHT,
            p.KS_UNSAFE_CHECK_BISHOP,
            p.KS_UNSAFE_CHECK_ROOK,
            p.KS_UNSAFE_CHECK_QUEEN,
        ];
"""
text = re.sub(r"let check_weights = \[\s*p\.KS_CHECK_KNIGHT,\s*p\.KS_CHECK_BISHOP,\s*p\.KS_CHECK_ROOK,\s*p\.KS_CHECK_QUEEN,\s*\];", replacement1.strip(), text)

# Replace the math loop that uses check_weights
replacement2 = """
        // ---- Assemble danger ----
        let mut danger_mg = attack_units;
        for i in 0..4 {
            danger_mg += safe_checks[i] * safe_check_weights[i];
            danger_mg += unsafe_checks[i] * unsafe_check_weights[i];
        }
"""
text = re.sub(r"// ---- Assemble danger ----[\s\S]*?danger_mg \+= unsafe_checks\[i\] \* check_weights\[i\];\s*\}", replacement2.strip(), text)

with open("src/eval/king.rs", "w") as f:
    f.write(text)
