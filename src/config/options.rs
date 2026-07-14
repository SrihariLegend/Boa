// ============================================================

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct EngineOptions {
    pub eval: EvalOptions,
    pub search: SearchOptions,
    pub syzygy: SyzygyOptions,
    pub book: BookOptions,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct EvalOptions {
    pub material_scale: i32,
    pub pst_scale: i32,
    pub mobility_scale: i32,
    pub pawn_structure_scale: i32,
    pub king_safety_scale: i32,
    pub space_scale: i32,
    pub threats_scale: i32,
    /// Multiplier applied to the final blended score (after all components
    /// and phase blending).  100 = no change, 200 = double.
    pub global_scale: i32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct SearchOptions {
    pub threads: usize,
    pub lazy_smp: bool,
    pub see: bool,
    pub see_qsearch_pruning: bool,
    pub forward_futility_pruning: bool,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct BookOptions {
    pub enabled: bool,
    pub path: String,
}

impl Default for BookOptions {
    fn default() -> Self {
        Self {
            enabled: true,
            path: String::new(),
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct SyzygyOptions {
    pub path: String,
    pub probe_depth: u32,
    pub probe_limit: usize,
    pub fifty_move_rule: bool,
}
