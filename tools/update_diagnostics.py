import re

with open("../src/diagnostics/mod.rs", "r") as f:
    content = f.read()

content = content.replace("pub fn eval_dataset(path: &str) {", """pub fn eval_dataset(path: &str, params_path: Option<&String>) {
    if let Some(p) = params_path {
        let file = std::fs::File::open(p).expect("Failed to open params file");
        let reader = std::io::BufReader::new(file);
        let loaded_params: crate::eval::params::EvalParams = serde_json::from_reader(reader).expect("Failed to parse params json");
        unsafe {
            crate::eval::params::PARAMS = loaded_params;
        }
    }
""")

with open("../src/diagnostics/mod.rs", "w") as f:
    f.write(content)
