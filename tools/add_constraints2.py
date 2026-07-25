with open("src/eval/params.rs", "r") as f:
    text = f.read()

fn_code = """
    pub fn enforce_constraints(&mut self) {}
"""
if "enforce_constraints" not in text:
    text = text.replace("pub const NUM_PARAMS", fn_code + "\n    pub const NUM_PARAMS")
    with open("src/eval/params.rs", "w") as f:
        f.write(text)
