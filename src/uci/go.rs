use super::*;
use crate::probe;
pub(super) struct GoContext<'a> {
    pub(super) board: &'a mut Board,
    pub(super) position_history: &'a [u64],
    pub(super) atk: &'a AttackTables,
    pub(super) z: &'a Zobrist,
    pub(super) tt: &'a TranspositionTable,
    pub(super) contempt: i32,
    pub(super) options: EngineOptions,
    pub(super) syzygy: Option<&'a SyzygyTablebase>,
    pub(super) stop_flag: &'a std::sync::atomic::AtomicBool,
    pub(super) game_id: u64,
    pub(super) search_id: u64,
}

pub(super) fn handle_go<'a>(tokens: impl Iterator<Item = &'a str>, go: GoContext<'_>) {
    let mut limits = Limits::default();
    let mut tok_iter = tokens.peekable();
    while let Some(tok) = tok_iter.next() {
        match tok {
            "depth" => {
                limits.max_depth = tok_iter.next().and_then(|t| t.parse().ok()).unwrap_or(64);
            }
            "nodes" => {
                limits.nodes = tok_iter.next().and_then(|t| t.parse().ok()).unwrap_or(0);
            }
            "movetime" => {
                limits.move_time = tok_iter.next().and_then(|t| t.parse().ok()).unwrap_or(0);
            }
            "wtime" => {
                limits.wtime = tok_iter.next().and_then(|t| t.parse().ok()).unwrap_or(0);
            }
            "btime" => {
                limits.btime = tok_iter.next().and_then(|t| t.parse().ok()).unwrap_or(0);
            }
            "winc" => {
                limits.winc = tok_iter.next().and_then(|t| t.parse().ok()).unwrap_or(0);
            }
            "binc" => {
                limits.binc = tok_iter.next().and_then(|t| t.parse().ok()).unwrap_or(0);
            }
            "movestogo" => {
                limits.moves_to_go = tok_iter.next().and_then(|t| t.parse().ok()).unwrap_or(0);
            }
            "infinite" => {
                limits.max_depth = 64;
            }
            "perft" => {
                let d: u32 = tok_iter.next().and_then(|t| t.parse().ok()).unwrap_or(1);
                run_perft(go.board, go.atk, go.z, d);
                return;
            }
            _ => {}
        }
    }

    // ---- Probe book BEFORE reading options (which are moved into SearchContext) ----
    static BOOK_WARNED: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);
    let book_move = if go.options.book.enabled {
        let book_path = if go.options.book.path.is_empty() {
            // Search: cwd, next to executable, then common names
            let mut candidates = vec!["komodo.bin".to_string(), "book.bin".to_string()];
            if let Ok(exe) = std::env::current_exe() {
                if let Some(dir) = exe.parent() {
                    candidates.push(dir.join("komodo.bin").to_string_lossy().to_string());
                    candidates.push(dir.join("book.bin").to_string_lossy().to_string());
                }
            }
            candidates
                .iter()
                .find(|p| std::path::Path::new(p).exists())
                .cloned()
        } else {
            Some(go.options.book.path.clone())
        };
        let result = book_path
            .and_then(|path| crate::book::Book::open(&path).ok().map(|book| (path, book)))
            .and_then(|(path, book)| {
                static LOADED: std::sync::atomic::AtomicBool =
                    std::sync::atomic::AtomicBool::new(false);
                if !LOADED.swap(true, std::sync::atomic::Ordering::Relaxed) {
                    println!(
                        "info string Book loaded: {path} ({} entries)",
                        book.num_entries
                    );
                }
                let mut rng = || go.board.hash ^ go.search_id;
                book.probe(go.board, &mut rng)
            });
        if result.is_none() && !BOOK_WARNED.swap(true, std::sync::atomic::Ordering::Relaxed) {
            println!(
                "info string Book enabled but no book file found (looked for komodo.bin, book.bin)"
            );
        }
        result
    } else {
        None
    };

    // Config event — once per search
    probe!(
        Config,
        ConfigEvent {
            tt_size_mb: go.tt.size_mb() as u32,
            material_scale: go.options.eval.material_scale,
            pst_scale: go.options.eval.pst_scale,
            mobility_scale: go.options.eval.mobility_scale,
            king_safety_scale: go.options.eval.king_safety_scale,
            pawn_structure_scale: go.options.eval.pawn_structure_scale,
            contempt: go.contempt,
            syzygy_enabled: go.syzygy.is_some(),
            max_depth: limits.max_depth,
            move_time: limits.move_time,
            wtime: limits.wtime,
            btime: limits.btime,
            winc: limits.winc,
            binc: limits.binc,
            moves_to_go: limits.moves_to_go,
        }
    );

    let result = if let Some(m) = book_move {
        println!("info string Book: {}", move_name(m));
        SearchResult {
            best_move: m,
            score: 0,
            depth: 0,
            nodes: 0,
            pv: vec![m],
        }
    } else {
        let history_for_search =
            go.position_history[..go.position_history.len().saturating_sub(1)].to_vec();
        let mut ctx = SearchContext::new(
            go.atk,
            go.z,
            go.tt,
            limits,
            history_for_search,
            go.contempt,
            go.options,
            go.syzygy,
            go.stop_flag,
            go.game_id,
            go.search_id,
        );
        search(go.board, &mut ctx)
    };

    println!("bestmove {}", move_name(result.best_move));
    let _ = io::stdout().flush();
}
