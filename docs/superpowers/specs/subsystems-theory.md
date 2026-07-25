# Boa Engine -- Subsystem Theory Reference

This document is an engineering reference for four major subsystems in the
Boa UCI chess engine: UCI protocol, PolyGlot opening books, Syzygy tablebases,
and the probe/diagnostics framework.

---

## 1. UCI Subsystem (`src/uci/`)

The UCI (Universal Chess Interface) handler lives in `src/uci/`, with five
modules: `loop`, `go`, `position`, `perft`, `legal`, `options`, `setoption`.
The public entry point is `uci::run()`.

### 1.1 Protocol State Machine

The main loop (`src/uci/loop.rs`) runs on the **main thread** and reads
commands from an **input thread** over an `mpsc::channel<String>`.  Two
concurrent loops exist:

| Thread | Responsibility |
|--------|---------------|
| Input thread | Reads `stdin` line-by-line, flips `stop_flag` for "go"/"stop"/"quit", sends every line through the channel. |
| Main thread | Receives lines from the channel, dispatches to handlers. Search blocks this thread synchronously. |

**Command dispatch table:**

| Command | Handler | Side effects |
|---------|---------|-------------|
| `uci` | inline | Prints engine identity, all UCI options, and `uciok`. |
| `isready` | inline | Prints `readyok`. |
| `ucinewgame` | inline | Increments `game_id`, resets board to startpos, clears history, clears TT via `tt.clear()`. |
| `setoption` | `handle_setoption()` | Parses `name`/`value` tokens, updates TT size, contempt, options, or Syzygy tablebase. |
| `position` | `handle_position()` | Parses `startpos`/`fen` + moves, updates board and position history. |
| `go` | `handle_go()` | Builds `Limits` from tokens, probes opening book, constructs `SearchContext`, calls `search()`, prints `bestmove`. |
| `stop` | inline (no-op) | The input thread already set `stop_flag`; the search returns when it checks the flag. |
| `quit` | inline | Closes probe file, breaks out of loop, process exits. |
| `d`/`display` | inline | Calls `board.display()`. |
| `perft <depth>` | `run_perft()` | Runs divide-perft and prints results. |
| `eval` | inline | Calls `evaluate()`, prints score in cp. |
| `evalbd` | inline | Calls `evaluate_breakdown()`, prints all component scores by phase. |
| `restriction_features_header` | inline | Prints CSV header for restriction features dataset. |
| `restriction_features` | inline | Computes and prints a CSV row of restriction features. |
| `bench` | inline | Runs search bench at given depth. |

### 1.2 Position Command (`src/uci/position.rs`)

```
position [startpos | fen <fen-string>] [moves <move1> <move2> ...]
```

**Algorithm:**

1. Clear `position_history`.
2. If `startpos`: set board to `Board::startpos()`.
3. If `fen`: collect remaining tokens up to (but not including) `"moves"` via
   `collect_fen()`, then call `Board::from_fen()` with fallback to startpos.
4. Push initial `board.hash` onto `position_history`.
5. Emit a `Board` probe event (FEN truncated to 64 chars, non-pawn material,
   in-check, halfmove/fullmove counters).
6. For each remaining token (treated as UCI movetext):
   - Parse with `move_from_uci()`.
   - Find the legal move via `find_legal_move()` (generates all moves,
     verifies legality by making and checking for self-check).
   - `board.make_move(lm, z)`.
   - Push new `board.hash` onto `position_history`.

### 1.3 Go Command (`src/uci/go.rs`)

```
go [wtime <ms>] [btime <ms>] [winc <ms>] [binc <ms>]
   [movestogo <n>] [depth <n>] [nodes <n>] [movetime <ms>] [infinite]
```

**Parsed into `Limits` struct:**
- `max_depth`: from `depth` or 64 if `infinite`, default 64.
- `nodes`: from `nodes`, default 0 (unlimited).
- `move_time`: from `movetime`, default 0 (unlimited).
- `wtime`, `btime`, `winc`, `binc`: from corresponding tokens, default 0.
- `moves_to_go`: from `movestogo`, default 0.

**Pre-search flow:**

1. **PolyGlot book probe**: If `options.book.enabled` is true, search for
   a book file (see SS2). If a move is found, print `info string Book: <move>`,
   emit a `SearchResult` directly with depth=0, and skip the search entirely.
2. Emit `Config` probe event with TT size, eval scales, contempt, Syzygy
   status, and all time-control parameters.
3. Build `SearchContext` from `GoContext` fields (excluding the book move
   path) and call `search()`.
4. Print `bestmove <move>` and flush stdout.

### 1.4 Search Output Format

**During iterative deepening** (from `src/search/root.rs`):

```
info depth <n> score <cp|mate N> nodes <n> nps <n> time <ms> hashfull <n> pv <move1> <move2> ...
```

Fields after `score`:
- `nodes`: total nodes searched (full + qsearch).
- `nps`: nodes per second (`ctx.nodes * 1000 / elapsed`).
- `time`: elapsed milliseconds.
- `hashfull`: TT permill fullness (`tt.hashfull()`).
- `pv`: principal variation (space-separated UCI moves).

Mate scores are rendered as `mate <N>` where N is the distance to mate
(e.g., `mate 3` means mate in 3 plies).  Non-mate scores are `cp <N>`
in centipawns from the side-to-move perspective.

**Syzygy root probe** (depth 0):
```
info depth 0 score cp <n> nodes 0 time <ms> tbhits 1 string syzygy wdl <str> dtz <n>
```

**Post-search:** `bestmove <move>`

If the search completes zero iterations (time pressure before depth-1),
`best_move` falls back to the first legal move to avoid `bestmove 0000`
forfeiting the game.

### 1.5 Threading Model

- **Main thread**: Runs the UCI loop and calls `search()` synchronously.
- **Input thread**: A single daemon thread spawned early in `run()` that reads
  stdin and sets `stop_flag` (an `Arc<AtomicBool>`) immediately on `stop` or
  `quit`, and clears it on `go`.
- **Search threads** (Lazy SMP): When `options.search.threads > 1` and
  `lazy_smp` is enabled, `search()` spawns `threads-1` worker threads (using
  `std::thread::scope`) that all call `search_single()` sharing the same TT.
  The main thread runs `search_single()` with `is_main=true` and sets
  `stop_flag` when it finishes.  Worker results are merged (node counts
  summed).
- **Stop mechanism**: `search_single()` checks `stop_flag` every 4096 nodes
  (via `should_stop()`) and when `nodes >= limits.nodes` or
  `elapsed_ms() >= limits.move_time`.

---

## 2. PolyGlot Opening Book (`src/book.rs`)

### 2.1 Book File Format

PolyGlot `.bin` files are a flat array of 16-byte records, each:

| Offset | Size | Type | Field |
|--------|------|------|-------|
| 0 | 8 | u64 BE | Zobrist key |
| 8 | 2 | u16 BE | Move (PolyGlot encoding) |
| 10 | 2 | u16 BE | Weight (selection probability) |
| 12 | 4 | u32 BE | Learn data (unused) |

Entries are sorted by key ascending.  The entire file is read into a
`Vec<u8>`.  Validity check: `data.len() % 16 == 0`.

**PolyGlot move encoding:** bits 0-5 = to square, bits 6-11 = from square,
bits 12-14 = promotion piece (1=knight, 2=bishop, 3=rook, 4=queen, 0=no promo).

### 2.2 PolyGlot Key Hashing

The 781-element `POLYGLOT_RANDOM64[]` table is sourced from the PolyGlot 1.4
reference implementation (verified against python-chess).  Layout:

| Index range | Description |
|------------|-------------|
| 0-63 | Black pawn |
| 64-127 | White pawn |
| 128-191 | Black knight |
| 192-255 | White knight |
| 256-319 | Black bishop |
| 320-383 | White bishop |
| 384-447 | Black rook |
| 448-511 | White rook |
| 512-575 | Black queen |
| 576-639 | White queen |
| 640-703 | Black king |
| 704-767 | White king |
| 768 | White kingside castling |
| 769 | White queenside castling |
| 770 | Black kingside castling |
| 771 | Black queenside castling |
| 772-779 | En passant files a-h |
| 780 | Side to move (XOR when White) |

**Piece-mapping conversion** (Boa internal -> PolyGlot):
```
polyglot_pi = boa_pt_idx * 2 + (1 - boa_color_idx)
```

**En passant rule:** XOR the ep file key only if an enemy pawn is actually
positioned to capture (matching python-chess behavior).

**Known hash constants** (verified by tests):
- Startpos: `0x463B96181691FC9C`
- After 1.e4: `0x823C9B50FD114196`
- After 1.e4 e5: `0x0844931A6EF4B9A0`

### 2.3 Book Lookup Algorithm

```
fn probe(board, rng) -> Option<Move>:
    key = polyglot_hash(board)
    # Binary search for first matching key
    lo, hi = 0, num_entries
    while lo < hi:
        mid = (lo + hi) / 2
        if key_at(mid) < key: lo = mid + 1
        else: hi = mid
    if lo >= num_entries or key_at(lo) != key: return None

    # Collect all matching entries (max 32)
    total_weight = 0
    while idx matches and count < 32:
        moves_buf[count] = (raw_move, weight)
        total_weight += weight
        count += 1

    # Weighted random selection
    roll = rng() % total_weight
    for i in 0..count:
        if roll < weight[i]: return decode_move(moves_buf[i])
        roll -= weight[i]

    # Decode PolyGlot move -> Boa internal Move
```

The `rng` closure is seeded as `board.hash ^ search_id` (deterministic per
search).  Weights are u16; total weight and the random roll are computed in
u64 to avoid overflow.

### 2.4 Book UCI Options

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `OwnBook` | check | true | Enable/disable opening book |
| `BookPath` | string | "" | Explicit path to a .bin file |

Defined in `src/uci/options.rs::print_engine_options()` and parsed via
`EngineOptions::set_uci_option()` in `src/config/setters.rs`.

### 2.5 Exe-Relative Book Path Search

When `BookPath` is empty and `OwnBook` is enabled, the engine searches in this
order (in `src/uci/go.rs`, lines 61-73):

1. `komodo.bin` (CWD)
2. `book.bin` (CWD)
3. `<exe-dir>/komodo.bin`
4. `<exe-dir>/book.bin`

where `<exe-dir>` is `std::env::current_exe().parent()`.

A warning `"info string Book enabled but no book file found..."` is printed at
most once (static `BOOK_WARNED` atomic).  On success, `info string Book loaded:
{path} ({num_entries} entries)` is printed, also gated by an atomic.

---

## 3. Syzygy Tablebase (`src/syzygy/`)

### 3.1 Integration Approach

Boa uses the `shakmaty` and `shakmaty-syzygy` crates for tablebase probing.
This is a pure-Rust Syzygy implementation -- no FFI or external library.

**Architecture** (`src/syzygy/mod.rs`):

| File | Responsibility |
|------|---------------|
| `types.rs` | `SyzygyTablebase` struct (wraps `Tablebase<Chess>`, file count), `SyzygyRootProbe` result type |
| `tablebase.rs` | `load()`, `probe_score()`, `probe_root()` |
| `probe.rs` | `board_to_shakmaty()` conversion, `probe_position_score()`, WDL score conversion |
| `paths.rs` | File discovery (`add_directory`, `split_syzygy_paths`), probe conditions (`can_probe`) |
| `legal.rs` | `find_legal_move()` -- verifies a move is legal for Syzygy root probe |
| `constants.rs` | `TB_WIN_SCORE = 800_000`, `TB_CURSED_WIN_SCORE = 10` |

### 3.2 WDL vs DTZ

Boa probes **WDL** (Win/Draw/Loss) only.  DTZ values are returned as part of
the root probe for informational display but the engine does not use DTZ-based
search decisions.

**Score mapping from WDL:**

| WDL Result | Score formula | Notes |
|-----------|---------------|-------|
| Win | `TB_WIN_SCORE - ply` (800_000 - ply) | Decreases with ply to prefer shorter mates |
| CursedWin | `TB_CURSED_WIN_SCORE` (10) | Win under 50-move rule (barely above draw) |
| Draw | `SCORE_DRAW` (0) | - |
| BlessedLoss | `-TB_CURSED_WIN_SCORE` (-10) | Loss under 50-move rule (barely below draw) |
| Loss | `-TB_WIN_SCORE + ply` (-800_000 + ply) | Increases with ply to prefer longer losses |

When `fifty_move_rule` is enabled, the engine uses
`probe_wdl_after_zeroing()` (which gives unambiguous WDL) and falls back to
`probe_wdl()` (which can return `AmbiguousWdl`) with a score of +/-10 for
ambiguous results (since we cannot distinguish cursed-win from draw without
DTZ).

**At root:** `probe_root()` returns both the best move (from
`tables.best_move()`) and the WDL score, along with the DTZ value (for GUI
display via `tbhits` / `dtz` info strings).

### 3.3 Probe Conditions

The `can_probe()` function gates all probes:

```
can_probe(board, options, available_pieces, depth):
    if probe_limit == 0: return false          # Disabled
    if depth < probe_depth: return false        # Minimum remaining depth
    if board.castling != 0: return false        # No castling rights (Syzygy invariant)
    pieces = popcount(occupied)
    return 2 <= pieces <= min(probe_limit, available_pieces)
```

**Default configuration** (`src/config/defaults.rs`):
- `probe_depth`: 1 (probe at depth >= 1)
- `probe_limit`: 6 (up to 6-piece tables)
- `fifty_move_rule`: true

**Two probe contexts:**

1. **During search** (`probe_score`): called from `alpha_beta()` at leaf
   nodes.  Returns a `Score` that replaces the static eval when probing
   succeeds.

2. **At root** (`probe_root`): called at the start of `search_single()`.
   If a root-level tablebase hit occurs, the search returns immediately
   with depth=0 and prints Syzygy info.

### 3.4 File Discovery

Path configuration is from the `SyzygyPath` UCI option (comma or
semicolon-separated list of directories).  The `split_syzygy_paths()` function
first tries `;` as separator, then falls back to `std::env::split_paths()`
(OS path separator: `:` on Unix, `;` on Windows).

For each directory in the list, `add_directory()` iterates all entries and
calls `tables.add_file()` for each file.  Non-table files (detected via
`InvalidInput`/`InvalidData` errors) are silently skipped.

**File types loaded automatically** by `shakmaty_syzygy`:
- `.rtbw` (WDL)
- `.rtbz` (DTZ -- loaded as metadata, not used directly)

On success, the engine prints:
```
info string loaded <N> Syzygy files, max pieces <M>
```

---

## 4. Probe/Diagnostics Subsystem (`src/probe/`, `src/diagnostics/`)

### 4.1 Probe System Architecture

The probe bus (`src/probe/mod.rs`) is a global diagnostic event bus gated by
the `probes` Cargo feature flag.

**Feature flag:** `cargo build --release --features probes`

With the feature enabled, every module can emit typed events via `probe!()`
and `sample_probe!()` macros.  Without it, all macros expand to nothing (zero
compile-time cost).

**Pipeline:**

```
Module: probe!(Eval, EvalEvent { ... })
   |
   v
ProbeBus::get() -> Option<Arc<ProbeBus>>   (RwLock-guarded global)
   |
   v
serde_json::to_vec(&event) -> JSON bytes
   |
   v
SyncSender::try_send(json)                 (non-blocking, drops on full)
   |
   v
Probe-writer thread: BufWriter -> file
```

**One file per search.**  `probe_open!("logs")` is called at the start of
`run()` (before the UCI loop) -- it creates a file at
`logs/boa-probe-<unix-ms>.jsonl`.  The writer thread is spawned with name
`probe-writer` and runs until it receives an empty sentinel vector.

**Channel:** `sync_channel` with capacity 8192.  If the writer thread falls
behind, events are dropped (counter in `ProbeBus::dropped`).

**File format:** JSONL (one JSON object per line).  First line is the
`meta` header containing the field legend:

```json
{"typ":"meta","v":2,"fields":{<short-code->long-name mappings>}}
```

### 4.2 All Probe Event Types

Each event type is identified by a 2-3 character `typ` code (via serde tag).
Field names use short codes for token efficiency.

| typ | Event Struct | Variant Name | When Fired |
|-----|-------------|--------------|------------|
| `cf` | `ConfigEvent` | `Config` | Once per `go` command |
| `b` | `BoardEvent` | `Board` | Once per `position` command |
| `mg` | `MovegenEvent` | `Movegen` | Per position (movegen statistics) |
| `ev` | `EvalEvent` | `Eval` | Per evaluation call |
| `sn` | `SearchNodeEvent` | `SearchNode` | Per search node (sampled) |
| `ss` | `SearchSummaryEvent` | `SearchSummary` | Once per search end |
| `tt` | `TtProbeEvent` | `TtProbe` | Per TT probe/store |
| `tc` | `TtCutoffEvent` | `TtCutoff` | Per TT cutoff |
| `fp` | `FfpEvent` | `Ffp` | Per FFP decision |
| `rp` | `RfpEvent` | `Rfp` | Per RFP decision |
| `lm` | `LmrEvent` | `Lmr` | Per LMR reduction calculation |
| `nm` | `NullMoveEvent` | `NullMove` | Per null-move attempt |
| `se` | `SeeEvent` | `See` | Per SEE evaluation |
| `qs` | `QuiescenceEvent` | `Quiescence` | Per qsearch node (sampled) |
| `aw` | `AspirationEvent` | `Aspiration` | Per aspiration fail-low/high |
| `ii` | `IidEvent` | `Iid` | Per IID attempt |
| `mo` | `MoveOrderingEvent` | `MoveOrdering` | Per move picked |
| `ht` | `HistoryEvent` | `History` | Per history table maintenance event |
| `rt` | `RootEvent` | `Root` | Per completed iteration |
| `ti` | `TimeIterationEvent` | `TimeIteration` | Per iteration time-management decision |
| `tm` | `TimeManagementEvent` | `TimeManagement` | Once per search start |
| `tz` | `SyzygyEvent` | `Syzygy` | Per TB probe |
| `dd` | `DrawEvent` | `DrawDetection` | Per draw detection trigger |
| `md` | `MateDistanceEvent` | `MateDistance` | Per mate-distance pruning decision |
| `ch` | `ContHistoryEvent` | `ContHistory` | Per search summary (one per cont table) |
| `cr` | `CorrectionHistoryEvent` | `CorrectionHistory` | Per correction history update |
| `pc` | `ProbCutEvent` | `ProbCut` | Per ProbCut evaluation |
| `sx` | `SingularExtensionEvent` | `SingularExtension` | Per singular extension decision |
| `te` | `ThreatExtensionEvent` | `ThreatExtension` | Per threat extension decision |
| `re` | `RecaptureExtensionEvent` | `RecaptureExtension` | Per recapture extension decision |
| `xx` | (sentinel) | `Finish` | End-of-file marker |

### 4.3 Event Field Legends

The meta event embeds a short-code legend.  Key fields by event:

**Config (`cf`):** `ms`=tt_size_mb, `ma`=material_scale, `ps`=pst_scale, `mo`=mobility_scale, `ks`=king_safety_scale, `pa`=pawn_structure_scale, `co`=contempt, `sy`=syzygy_enabled, `md`=max_depth, `mt`=move_time, `wt`=wtime, `bt`=btime, `wi`=winc, `bi`=binc, `mg`=moves_to_go

**Board (`b`):** `f`=fen (truncated 64), `p`=phase, `nm`=non_pawn_material, `mo`=mobile_pieces, `of`=open_files, `ck`=in_check, `mr`=material_rule_score, `hm`=halfmove_clock, `fl`=fullmove_number

**SearchSummary (`ss`):** `td`=depth_completed, `ns`=total_nodes, `qs`=qsearch_nodes, `tm`=time_ms, `np`=nodes_per_sec, `bm`=best_move, `bs`=best_score, `sd`=sel_depth, `tt_p`=tt_probes, `tt_h`=tt_hits, `tt_c`=tt_cutoffs, `bc`=beta_cutoffs, `fc`=first_move_cutoffs, `nm_t`=null_move_tries, `nm_c`=null_move_cutoffs, `rp`=rfp_cutoffs, `fp_a`=ffp_attempts, `fp_p`=ffp_prunes, `lm_a`=lmr_attempts, `lm_r`=lmr_actual_reductions, `lm_rs`=lmr_re_searches, `se_w`=see_win_caps, `se_e`=see_equal_caps, `se_l`=see_loss_caps, `se_s`=see_loss_searched, `ii_t`=iid_triggers, `ii_s`=iid_successes, `tb_h`=tb_hits, `dr`=dropped_probe_events

**Eval (`ev`):** Full eval breakdown with mg/eg/cp pairs plus `mw`=mobility_white, `mb`=mobility_black, `ws`=white_score, `ss`=side_to_move_score

**CorrectionHistory (`cr`):** `cv`=correction_value, `re`=raw_eval, `ce`=corrected_eval, `df`=diff, `pc`=pawn_corr, `np`=nonpawn_corr, `cc`=cont_corr, `pl`=ply

**MoveOrdering (`mo`):** `ph`=phase_picked, `bf`=butterfly_score, `kh`=killer_score, `ch`=counter_score, `ca`=capture_history_score, `mv`=mvv_lva_base, `tt`=tt_move_bonus, `pr`=promotion_bonus

**Syzygy (`tz`):** `rs`=result, `dm`=distance_to_mate, `pc`=piece_count, `dz`=dtz_value, `wp`=wdl_probe_success

**TimeIteration (`ti`):** `st`=stability, `sf`=stability_factor, `sd`=score_delta, `sc`=score_factor, `nb`=not_best_pct, `nf`=node_factor, `cf`=combined_factor, `at`=adjusted_time, `dc`=decision

### 4.4 Sampling

`sample_probe!(rate, variant, struct { fields })` fires 1 in `rate` calls
using a thread-local counter (`SAMPLE_CTR`).  Rate=1 means always (same as
`probe!`).  This is used for high-frequency events like per-node probes.

### 4.5 How to Build with Probes

```sh
# Build with probes enabled
cargo build --release --features probes

# Build normally (probes disabled, zero runtime cost)
cargo build --release
```

When enabled, the engine creates JSONL files in `logs/` relative to CWD.
Each file covers one search (from `go` to bestmove).

### 4.6 Diagnostics Module (`src/diagnostics/`)

The `src/diagnostics/` module is separate from the probe system.  It provides
offline feature extraction for engine research, available as UCI commands
(not feature-gated):

| UCI command | Function | Output |
|------------|----------|--------|
| `restriction_features_header` | Prints CSV column names | Header line |
| `restriction_features` | `extract_restriction_features()` | CSV row with eval breakdown, pawn breaks, piece redeployments |
| `eval_dataset` | `eval_dataset()` | MSE of current eval params against a FEN+result dataset |

**RestrictionFeatures** captures 28 fields per position:
- FEN, side-to-move, static eval (cp), white score (cp), game phase
- Eval component broken down: material, PST, mobility, pawn structure, king safety (each as mg/eg/cp)
- Pawn breaks: white/black total and liberating
- Piece redeployments: white/black

Constants from the analysis: `LIBERATING_MOBILITY_GAIN = 5`,
`REDEPLOYMENT_MOBILITY_GAIN = 3`.

The `eval_dataset` function computes Mean Squared Error between eval output
and game results using sigmoid with K=2.0 (empirical: 200cp ~= 0.73 win rate).
It uses `rayon` for parallel processing and supports loading custom eval
`EvalParams` from JSON files.

---

## Integration Points Between Subsystems

```
UCI loop (run)
  |
  |-- position -> BoardProbeEvent
  |-- go -> book probe (skip search if hit)
  |      |-> ConfigProbeEvent
  |      |-> SearchContext::new(syzygy, options, limits, ...)
  |      |-> search()
  |             |-> root: Syzygy probe (skip iteration if hit)
  |             |-> iterative deepening + aspiration
  |             |   |-> per-node: TT, alpha-beta, pruning
  |             |   |   |-> Syzygy probe (leaves, if conditions met)
  |             |   |   |-> probe events (sampled)
  |             |   |-> per-iteration: TimeIteration probe
  |             |-> SearchSummaryProbeEvent
  |             |-> ContHistory probes
  |-> bestmove output
```

---

## Key Constants Reference

| Constant | Value | Location | Purpose |
|----------|-------|----------|---------|
| `TB_WIN_SCORE` | 800_000 | `syzygy/constants.rs` | Syzygy win score (above any possible search score) |
| `TB_CURSED_WIN_SCORE` | 10 | `syzygy/constants.rs` | Cursed win (just above draw) |
| `ASPIRATION_DELTA` | 25 | `search/constants.rs` | Aspiration window half-width (cp) |
| `ASPIRATION_MIN_DEPTH` | 4 | `search/constants.rs` | Minimum depth for aspiration |
| `RFP_MAX_DEPTH` | 8 | `search/constants.rs` | Maximum depth for reverse futility pruning |
| `RFP_MARGIN_PER_DEPTH` | 60 | `search/constants.rs` | RFP margin per depth ply (quadratic) |
| `FFP_MARGIN_PER_DEPTH` | 50 | `search/constants.rs` | FFP margin per depth ply |
| `FFP_MAX_DEPTH` | 4 | `search/constants.rs` | Maximum depth for forward futility pruning |
| `LMR_MIN_DEPTH` | 3 | `search/constants.rs` | Minimum depth for LMR |
| `LMR_FULL_DEPTH_MOVES` | 3 | `search/constants.rs` | Moves before LMR kicks in |
| `LMR_LOG_DIVISOR` | 2.0 | `search/constants.rs` | LMR divisor (smaller = more reduction) |
| `HISTORY_GRAVITY` | 16384 | `search/constants.rs` | Asymptotic limit for history values |
| `DELTA_PRUNING_MARGIN` | 200 | `search/constants.rs` | Delta pruning margin (cp) |
| `MOVE_OVERHEAD_MS` | 30 | `search/constants.rs` | GUI latency reserve (ms) |
| `DEFAULT_MOVES_TO_GO` | 30 | `search/constants.rs` | Fallback moves estimation |
| `HARD_TIME_MULTIPLIER` | 5 | `search/constants.rs` | Hard-limit = soft * 5 |
| `MIN_MOVE_TIME_MS` | 10 | `search/constants.rs` | Minimum time per move |
| `CHANNEL_CAP` | 8192 | `probe/mod.rs` | Probe channel capacity |
| POLYGLOT_RANDOM64 | [781] | `book.rs` | Complete PolyGlot random table |
