#[test]
fn dump_it() {
    boa::eval::params::init_params();
    std::fs::write("params_best.json", boa::eval::params::dump_params()).unwrap();
}
