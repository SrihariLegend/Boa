// boa - a UCI chess engine
// Architecture: bitboard move generation, classical evaluation, and alpha-beta search.

fn main() {
    // Initialize eval params before anything else
    boa::eval_init_params();

    let args: Vec<String> = std::env::args().collect();
    if args.len() > 1 && args[1] == "eval-dataset" {
        let params_path = if args.len() > 3 { Some(&args[3]) } else { None };
        boa::diagnostics::eval_dataset(&args[2], params_path);
        return;
    }
    if args.len() > 1 && args[1] == "dump-params" {
        println!("{}", boa::eval_params_dump());
        return;
    }
    boa::uci::run();
}
