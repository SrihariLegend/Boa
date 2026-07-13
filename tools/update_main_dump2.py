with open("../src/main.rs", "r") as f:
    content = f.read()

content = content.replace(
"""        unsafe {
            println!("{}", serde_json::to_string(&crate::eval::params::PARAMS).unwrap());
        }""",
"""        println!("{}", boa::eval_params_dump());""")

with open("../src/main.rs", "w") as f:
    f.write(content)
