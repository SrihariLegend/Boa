with open("src/diagnostics/mod.rs", "r") as f:
    text = f.read()

# Instead of relying on order, we will output the FEN hash alongside the eval so python can sort them!
# Actually, the simplest fix is to NOT use par_iter for the printing step, OR just collect into a Vec and then print.

replacement = """
    let results: Vec<_> = lines
        .par_iter()
        .filter_map(|line| {
            if line.is_empty() { return None; }
            let parts: Vec<&str> = line.split_whitespace().collect();
            if parts.len() < 7 { return None; }
            let fen = parts[0..6].join(" ");
            let result_str = parts.last().unwrap().replace("[", "").replace("]", "").replace("\\"", "");
            let result: f64 = result_str.parse().unwrap_or(-1.0);
            if result < 0.0 { return None; }

            if let Some(board) = crate::board::Board::from_fen(&fen) {
                // We create a fresh cache per position since we can't map_init easily here, 
                // but actually PawnEvalCache is cheap to create or we can just pass an empty one
                let mut pawn_cache = std::cell::RefCell::new(crate::eval::PawnEvalCache::new());
                let ctx = crate::eval::EvalContext { atk: &atk, options: &options, pawn_cache: &pawn_cache };
                let score = crate::eval::evaluate(&board, &ctx);
                let white_score = if board.side == crate::types::Color::White { score } else { -score };
                let p = 1.0 / (1.0 + 10_f64.powf(-white_score as f64 * k));
                let error = (p - result).powi(2);
                return Some((error, white_score, result));
            }
            None
        })
        .collect();

    let mut total_error = 0.0;
    let count = results.len();
    
    for (err, ws, res) in results {
        total_error += err;
        if std::env::var("BOA_DUMP_EVALS").is_ok() {
            println!("{} {}", ws, res);
        }
    }

    if count > 0 {
        println!("MSE: {}", total_error / count as f64);
    } else {
        println!("MSE: 0.0");
    }
}
"""

import re
# We need to replace the entire `let (total_error, count) = lines.par_iter()...` block
text = re.sub(r"let \(total_error, count\) = lines\s*\.par_iter\(\)[\s\S]*?else \{\s*println!\(\"MSE: 0\.0\"\);\s*\}", replacement, text)

with open("src/diagnostics/mod.rs", "w") as f:
    f.write(text)
