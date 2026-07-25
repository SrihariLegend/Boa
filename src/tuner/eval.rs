use crate::board::Board;
use crate::eval::params::{get_params, set_params, EvalParams};
use crate::eval::{evaluate, EvalContext, PawnEvalCache};
use crate::movegen::AttackTables;
use crate::config::EngineOptions;
use rayon::prelude::*;
use std::fs::File;
use std::io::{BufRead, BufReader};
use std::cell::RefCell;
use std::time::Instant;

const K_CONSTANT: f64 = 0.00573;

pub fn tune_eval(dataset_path: &str) {
    println!("Loading dataset from {} into RAM...", dataset_path);
    let file = File::open(dataset_path).expect("Failed to open dataset");
    let reader = BufReader::new(file);

    let mut positions = Vec::new();
    for line in reader.lines().flatten() {
        let parts: Vec<&str> = line.split_whitespace().collect();
        if parts.len() < 7 { continue; }
        let fen = parts[0..6].join(" ");
        let res_str = parts.last().unwrap().replace("[", "").replace("]", "").replace("\"", "");
        if let Ok(res) = res_str.parse::<f64>() {
            if let Some(board) = Board::from_fen(&fen) {
                positions.push((board, res));
            }
        }
    }
    let n = positions.len();
    println!("Loaded {} positions into RAM. Starting pure Native SPSA optimization...", n);

    let atk = AttackTables::init();
    let options = EngineOptions::default();

    let mut current_params = *get_params();
    let num_params = EvalParams::NUM_PARAMS;

    let mut current_slice = vec![0.0; num_params];
    for i in 0..num_params {
        current_slice[i] = current_params.as_slice()[i] as f64;
    }

    let c_base = 2.0; // Wider perturbations
    let a_base = 100.0; // Needs to be massive because the gradient (prob difference) is tiny // Safer boosted learning rate
    let alpha = 0.602;
    let gamma = 0.101;
    let big_a = 1000.0;

    let evaluate_dataset = |params: &EvalParams| -> f64 {
        set_params(*params);
        let (total_loss, _) = positions.par_iter().map_init(
            || RefCell::new(PawnEvalCache::new()),
            |pawn_cache, (board, res)| {
                let ctx = EvalContext {
                    atk: &atk,
                    options: &options,
                    pawn_cache: &pawn_cache,
                };
                let score_cp = crate::eval::evaluate(board, &ctx);
                let white_score = if board.side == crate::types::Color::White { score_cp } else { -score_cp };
                
                let exp = (-K_CONSTANT * white_score as f64).clamp(-50.0, 50.0);
                let prob = 1.0 / (1.0 + exp.exp());
                let err = prob - res;
                (err * err, 1)
        }).reduce(|| (0.0, 0), |a, b| (a.0 + b.0, a.1 + b.1));
        total_loss / n as f64
    };

    let mut best_loss = evaluate_dataset(&current_params);
    println!("Baseline Sigmoid Loss: {:.8}", best_loss);

    let start_time = Instant::now();

    for k_iter in 1..=10000 {
        let ak = a_base / ((k_iter as f64 + big_a).powf(alpha));
        let ck = c_base / ((k_iter as f64).powf(gamma));

        let mut delta = vec![0.0; num_params];
        for d in delta.iter_mut() {
            *d = if rand::random::<bool>() { 1.0 } else { -1.0 };
        }

        // --- Plus Evaluation ---
        let mut plus_params = current_params.clone();
        for i in 0..num_params {
            let val = current_params.as_slice()[i] as f64 + ck * delta[i];
            plus_params.as_mut_slice()[i] = val.round() as i32;
        }
        plus_params.enforce_constraints();
        let loss_plus = evaluate_dataset(&plus_params);

        // --- Minus Evaluation ---
        let mut minus_params = current_params.clone();
        for i in 0..num_params {
            let val = current_params.as_slice()[i] as f64 - ck * delta[i];
            minus_params.as_mut_slice()[i] = val.round() as i32;
        }
        minus_params.enforce_constraints();
        let loss_minus = evaluate_dataset(&minus_params);

        // --- SPSA Gradient Update ---
        for i in 0..num_params {
            let grad = (loss_plus - loss_minus) / (2.0 * ck * delta[i]);
            // Accumulate in f64 slice so small gradients don't round to 0!
            current_slice[i] -= ak * grad;
        }

        // Convert accumulated floats to integers for evaluation
        for i in 0..num_params {
            current_params.as_mut_slice()[i] = current_slice[i].round() as i32;
        }
        current_params.enforce_constraints();
        
        // Sync the constraints back to the float slice so it doesn't drift forever
        // into negative/positive infinity against a hard constraint wall!
        for i in 0..num_params {
            // If the integer constraint clamped the value, clamp the float too!
            let clamped_int = current_params.as_slice()[i];
            let raw_float = current_slice[i];
            
            // If the float is wildly outside the clamped int (e.g. float is -5.0 but int was clamped to 0)
            // we should pull the float back to the boundary so it doesn't build up infinite "ghost" momentum.
            if (raw_float - clamped_int as f64).abs() > 1.0 {
                current_slice[i] = clamped_int as f64;
            }
        }
        
        let center_loss = evaluate_dataset(&current_params);
        let mut marker = "";
        
        if center_loss < best_loss {
            best_loss = center_loss;
            marker = "⭐ NEW BEST";
            let json = serde_json::to_string(&current_params).unwrap();
            std::fs::write("params_best.json", json).unwrap();
        }

        let elapsed = start_time.elapsed().as_secs_f64();
        let iters_per_sec = k_iter as f64 / elapsed;
        println!("Iter {:03} | Sigmoid Loss: {:.8} | {:.2} iter/s {}", k_iter, center_loss, iters_per_sec, marker);
    }
}
