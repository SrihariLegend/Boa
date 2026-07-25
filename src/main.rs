fn main() {
    boa::eval_init_params();

    let args: Vec<String> = std::env::args().collect();
    if args.len() > 1 {
        match args[1].as_str() {
            "eval-dataset" => {
                let params_path = if args.len() > 3 { Some(&args[3]) } else { None };
                boa::diagnostics::eval_dataset(&args[2], params_path);
                return;
            }
            "dump-params" => {
                println!("{}", boa::eval_params_dump());
                return;
            }
            "tune-eval" => {
                if args.len() < 3 {
                    println!("Usage: boa tune-eval <dataset.epd>");
                    return;
                }
                boa::tuner::eval::tune_eval(&args[2]);
                return;
            }
            "tune-search" => {
                boa::tuner::search::tune_search();
                return;
            }
            _ => {}
        }
    }
    boa::uci::run();
}
