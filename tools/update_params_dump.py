with open("../src/eval/params.rs", "r") as f:
    content = f.read()

content += """
pub fn dump_params() -> String {
    unsafe { serde_json::to_string(&PARAMS).unwrap() }
}
"""

with open("../src/eval/params.rs", "w") as f:
    f.write(content)
