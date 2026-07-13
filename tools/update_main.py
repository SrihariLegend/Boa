with open("../src/main.rs", "r") as f:
    content = f.read()

content = content.replace(
"""    if args.len() > 1 && args[1] == "eval-dataset" {
        boa::diagnostics::eval_dataset(&args[2]);
        return;
    }""",
"""    if args.len() > 1 && args[1] == "eval-dataset" {
        let params_path = if args.len() > 3 { Some(&args[3]) } else { None };
        boa::diagnostics::eval_dataset(&args[2], params_path);
        return;
    }""")

with open("../src/main.rs", "w") as f:
    f.write(content)
