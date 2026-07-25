import re

with open("src/search/constants.rs", "r") as f:
    content = f.read()

def patch_constant(content, name, type_str, new_val):
    pattern = r"(pub\(in crate::search\) const " + name + r":\s*" + type_str + r"\s*=\s*)[0-9._]+;"
    rep = rf"\g<1>{new_val:.2f};" if type_str == "f64" else rf"\g<1>{int(new_val)};"
    return re.sub(pattern, rep, content)

# Inject High-Speed, Deep-Search Parameters for Bullet Chess
content = patch_constant(content, "LMR_LOG_DIVISOR", "f64", 1.65) # Aggressive pruning = high depth
content = patch_constant(content, "LMR_MIN_DEPTH", "i32", 3)
content = patch_constant(content, "LMR_FULL_DEPTH_MOVES", "usize", 2) 

content = patch_constant(content, "RFP_MARGIN_PER_DEPTH", "i32", 65)
content = patch_constant(content, "RFP_MAX_DEPTH", "i32", 8)

content = patch_constant(content, "FFP_MARGIN_PER_DEPTH", "i32", 70)
content = patch_constant(content, "FFP_MAX_DEPTH", "i32", 6)
content = patch_constant(content, "FFP_W_IDX", "f64", 40.0)
content = patch_constant(content, "FFP_W_HIST", "f64", 20.0)

content = patch_constant(content, "NULL_MOVE_MIN_DEPTH", "i32", 3)
content = patch_constant(content, "ASPIRATION_DELTA", "i32", 25) # Stop re-searches from tanking NPS
content = patch_constant(content, "ASPIRATION_MIN_DEPTH", "u32", 4)

with open("src/search/constants.rs", "w") as f:
    f.write(content)

print("Applied High-Speed Bullet Chess Parameters.")
