pub mod tuner;
pub mod board;
pub mod book;
pub mod config;
pub mod diagnostics;
pub mod eval;
pub mod movegen;
pub mod probe;
pub mod search;
pub mod syzygy;
pub mod tt;
pub mod types;
pub mod uci;
pub fn eval_params_dump() -> String {
    crate::eval::params::dump_params()
}
pub fn eval_init_params() {
    crate::eval::params::init_params();
}
