with open("../src/main.rs", "r") as f:
    content = f.read()

content = content.replace(
"""        boa::diagnostics::eval_dataset(&args[2], params_path);
        return;
    }""",
"""        boa::diagnostics::eval_dataset(&args[2], params_path);
        return;
    }
    if args.len() > 1 && args[1] == "dump-params" {
        unsafe {
            println!("{}", serde_json::to_string(&crate::eval::params::PARAMS).unwrap());
        }
        return;
    }""")

with open("../src/main.rs", "w") as f:
    f.write(content)
