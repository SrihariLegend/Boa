// ============================================================
// diagnostics.rs - offline feature extraction for engine research
// ============================================================

use crate::board::{Board, Zobrist};
use crate::config::EngineOptions;
use crate::eval::{evaluate_breakdown, side_mobility, EvalContext};
use crate::movegen::{gen_moves, AttackTables};
use crate::types::*;

mod pawn_breaks;
mod redeployment;
mod restriction;
#[cfg(test)]
mod tests;

pub(in crate::diagnostics) use pawn_breaks::*;
pub(in crate::diagnostics) use redeployment::*;
pub(in crate::diagnostics) use restriction::{
    LIBERATING_MOBILITY_GAIN, REDEPLOYMENT_MOBILITY_GAIN,
};

pub use restriction::{extract_restriction_features, RestrictionFeatures};

use crate::eval::PawnEvalCache;
use std::cell::RefCell;
use std::fs::File;
use std::io::{BufRead, BufReader};
use rayon::prelude::*;

pub fn eval_dataset(path: &str, params_path: Option<&String>) {
    if let Some(p) = params_path {
        let file = std::fs::File::open(p).expect("Failed to open params file");
        let reader = std::io::BufReader::new(file);
        let loaded_params: crate::eval::params::EvalParams = serde_json::from_reader(reader).expect("Failed to parse params json");
        crate::eval::params::set_params(loaded_params);
    }

    let file = File::open(path).expect("Failed to open dataset");
    let reader = BufReader::new(file);

    let atk = AttackTables::init();
    let options = EngineOptions::default();
    
    // Read all lines into memory so we can parallelize
    let lines: Vec<String> = reader.lines().filter_map(|l| l.ok()).collect();

    let k = 2.0 / 400.0;  // K=2.0: sigmoid(200cp) ≈ 0.73 = empirical win rate of +2 pawns

    let (total_error, count) = lines.par_iter()
        .map_init(
            || {
                // Initialize thread-local pawn cache
                RefCell::new(PawnEvalCache::new())
            },
            |pawn_cache, line| {
                if line.is_empty() { return (0.0, 0); }
                
                let parts: Vec<&str> = line.split_whitespace().collect();
                if parts.len() < 7 { return (0.0, 0); }
                
                let fen = parts[0..6].join(" ");
                let result_str = parts.last().unwrap().replace("[", "").replace("]", "").replace("\"", "");
                let result: f64 = result_str.parse().unwrap_or(-1.0);
                
                if result < 0.0 { return (0.0, 0); }

                if let Some(board) = Board::from_fen(&fen) {
                    let ctx = EvalContext {
                        atk: &atk,
                        options: &options,
                        pawn_cache: pawn_cache,
                    };
                    
                    let score = crate::eval::evaluate(&board, &ctx);
                    let white_score = if board.side == Color::White { score } else { -score };
                    
                    let p = 1.0 / (1.0 + 10_f64.powf(-white_score as f64 * k));
                    let error = (p - result).powi(2);
                    
                    return (error, 1);
                }
                (0.0, 0)
            }
        )
        .reduce(|| (0.0, 0), |a, b| (a.0 + b.0, a.1 + b.1));

    if count > 0 {
        println!("MSE: {}", total_error / count as f64);
    } else {
        println!("MSE: 0.0");
    }
}
