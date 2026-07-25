use std::process::Command;

pub fn tune_search() {
    println!("Launching Optuna Search Tuner...");
    let status = Command::new("python3")
        .arg("tools/tune_search_sts.py")
        .status()
        .expect("Failed to execute tools/tune_search_sts.py");

    if !status.success() {
        eprintln!("Tuner exited with error code: {}", status);
    }
}
