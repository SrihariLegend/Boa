use super::*;
pub(super) fn print_engine_options() {
    let defaults = EngineOptions::default();

    // --- Eval component scales (percentage: 100 = default, 200 = double) ---
    let scales: &[(&str, i32)] = &[
        ("MaterialScale", defaults.eval.material_scale),
        ("PSTScale", defaults.eval.pst_scale),
        ("MobilityScale", defaults.eval.mobility_scale),
        ("PawnStructureScale", defaults.eval.pawn_structure_scale),
        ("KingSafetyScale", defaults.eval.king_safety_scale),
        ("SpaceScale", defaults.eval.space_scale),
        ("ThreatsScale", defaults.eval.threats_scale),
    ];
    for (name, default) in scales {
        println!("option name {name} type spin default {default} min 0 max 500");
    }

    // --- Global eval multiplier ---
    println!(
        "option name EvalScale type spin default {} min 10 max 500",
        defaults.eval.global_scale
    );

    // --- Search toggles ---
    println!(
        "option name LazySMP type check default {}",
        defaults.search.lazy_smp
    );
    println!("option name SEE type check default {}", defaults.search.see);
    println!(
        "option name SEEPruning type check default {}",
        defaults.search.see_qsearch_pruning
    );
    println!(
        "option name FutilityPruning type check default {}",
        defaults.search.forward_futility_pruning
    );

    // --- Opening book ---
    println!(
        "option name OwnBook type check default {}",
        defaults.book.enabled
    );
    println!(
        "option name BookPath type string default {}",
        defaults.book.path
    );
}
