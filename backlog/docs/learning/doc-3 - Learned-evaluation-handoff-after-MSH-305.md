---
id: doc-3
title: Learned-evaluation handoff after MSH-305
type: guide
created_date: '2026-12-10T20:37:00Z'
updated_date: '2026-12-13T14:52:00Z'
---
Status on 2026-12-10, `main` at 0e190a1. Written for an agent that continues
this work without the chat history, for example ChatGPT with repository
access.

Chess stages 1–4 and independent 384-pair confirmation are complete. MSH-55.6 (Iterative Self-Improvement) records the pass decision, the audited confirmation bank, funding and the next decision. Future exposure checks must include both scaling banks, the independent confirmation bank and any technical replacements. Sections 1–5 preserve the campaign’s earlier starting state.

## 1. Read first

- `AGENTS.md`: the process. It is binding. In particular:
  - the US$10-per-task spending rule and the approved tranche below;
  - heavy compute only on Google Cloud Batch, images only by Cloud Build;
  - no run output in Git;
  - Backlog changes through the `backlog` CLI;
  - ASD-STE100 English;
  - task references as ID plus title.
- doc-2, "Learned-evaluation campaign proposal after MSH-55.6"
  (`backlog/docs/learning/`): the approved plan. Sections 6, 8 and 10 define
  the stages, the screen and the gates.
- doc-1: research history up to MSH-55.6. Its code table (section with
  `tools/learning/bootstrap/...`) is out of date; section 3 below replaces it.
- `docs/m5/learned-stack.md`: how-to for the network, generator, trainer,
  cloud image and campaign tools.
- Tasks: MSH-55.6 (Iterative Self-Improvement, In Progress, assignee
  @claude), MSH-135.1 (Standard Shogi Learned-Evaluation Pilot, To Do).

## 2. Decisions John made

- **2026-12-10:** approved doc-2 revision 2, first tranche, cap US$80.
  - Chess stages 0–2: US$63.
  - Standard Shogi S1: US$15 (MSH-135.1).
  - Gate 1 decides any further tranche.
  - Every formal test needs a separate approval.
  - F1 stays the incumbent.
- **Product build target:** Rust safety is important, so x86-64 builds
  target x86-64-v3 with no `unsafe` code (`.cargo/config.toml`). aarch64 keeps
  its default target.

## 3. What exists now

**Done tasks**
- MSH-306 (Generic Learned-Evaluation Stack).
- MSH-305 (Learning Pipeline Consolidation).

**Spend from the tranche:** about US$0.55, all on image builds and short
check jobs.

### Network and model format

- Model format 2 is the only format that the engine loads.
  - Rust: `crates/mshogi-search/src/learned.rs` and `chess_model.rs`.
  - Python: `tools/learning/template.py` and `chess_template.py`.
- The bundled F1 is `b392c294f3829c2a636484d7d9526e1c3ae99e256d7a41af317ec72e4fced8dc`
  (`desktop/src-tauri/models/`).
  - It is the exact re-encoding of F1's original format-1 export `a2124a2b…`.
  - The F1 generation record is `36c869f3…`.
  - The frozen classical generation is `33cf3c46…`.
- Feature maps: piece-square 768 and King-mirror-4.
- Components:
  - activations: CReLU and SCReLU;
  - linear bypass;
  - output buckets by piece count;
  - royal buckets.
- The loader proves at load time that the i16 accumulators and the readout
  cannot overflow.

### Self-play, data and training

- **Generator:** `crates/mshogi-search/examples/selfplay/`.
  - Fixed nodes per move and random opening plies.
  - Deterministic game order, so a smaller dataset is a prefix of a larger
    one.
  - 38-byte records with the search score and the game result.
  - Openings are a JSONL file with one `{"fen": ...}` or `{"moves": [...]}`
    per line.
- **Shard reader:** `tools/learning/shards.py`. It reports yield, unique
  positions, duplicates and the piece-count distribution, and `overlap`
  compares datasets.
- **Trainer:** `tools/learning/fit.py`.
  - Any template shape.
  - Validation split by a game hash.
  - An export after each epoch.
  - `initialize_from` starts a wider model from F1 with F1's exact scores.
- **Cloud worker:** `tools/learning/stack.py` with the operations `speed`,
  `generate` and `fit`.
- **Speed on C3** (Xeon 8481C, one thread), million nodes per second:

  | Evaluator | Mnodes/s | Compared with F1 |
  | --- | --- | --- |
  | Classical | 0.95 | — |
  | F1 / A0 | 1.70 | — |
  | A1 | 1.59 | −7% |
  | A2 | 1.29 | −24% |
  | A2 with King buckets | 0.97 | −43% |

### Campaign tools (`tools/learning/campaign/`)

| Module | Purpose |
| --- | --- |
| `jobs` | Batch submission, wait on the Pub/Sub terminal event, one worker that checks the campaign identity |
| `objects` | Digest-bound JSON objects |
| `families` | Opening identities, exposure ledger, source-balanced reservation |
| `matches` | Paired color-swapped native games, technical reviews |
| `estimate` | Pair strength, source-stratified score, paired differences, ordered SPRT |
| `clock` | Development, confirmation and regression blocks, disjoint same-source replacements |
| `screen` | Adaptive multi-candidate screen of doc-2 section 8 |
| `formal` | Ordered SPRT checked against a digest-bound approved plan; promotion on H1 |
| `operations` | `clock`, `screen`, `formal` and their `-result` steps for any campaign module |
| `replay` | Re-derive stored decisions |

### Campaign modules (`tools/learning/campaigns/`)

- `msh555`, `msh556`, `msh556_leaves`: the finished campaigns.
  - `python -m tools.learning.campaign.replay msh555 msh556 msh556_leaves`
    re-derives all 12 stored decisions.
- `msh556_leaves.EXPOSURE`: the exposure ledger, about 1.04 million exposed
  keys.
  - It includes the whole 3,200-family formal bank.
  - All 2,294 unplayed families stay reserved. Indices 1082, 1154, 1693 and
    2582 have earlier self-play prefix exposures. Index 958 has reservation-only
    exposure. John must decide their eligibility before a future formal test
    (doc-2 section 3).
- `msh305`: the end-to-end check. It is the smallest example of a running
  campaign module.

### Cloud image

- Image: `us-central1-docker.pkg.dev/mshogi/mshogi-experiments/stack@sha256:821ccfb58a184b8f311b1053cd976d47b5a4b483ed71cfe8c6952f3191186270`
  (commit 409547b).
- It holds:
  - the generator and the speed probe;
  - the trainer;
  - the `mshogi` engine and the `mshogi-match` runner;
  - the strength helper;
  - the native opening-identity module.
- Rebuild it from a new commit when the code changes (see `learned-stack.md`).

## 4. Next work: MSH-55.6 stage 1 (doc-2 sections 6.2, 5, 8)

1. **Claim MSH-55.6 on `main`.** It is already In Progress for @claude. A
   different agent records the change of worker in the notes.
2. **Write the campaign module** `tools/learning/campaigns/msh556_stages.py`:
   - store `learning/chess/mshogi.chess.match.v1/sources/self-improvement-556-stages-v1`,
     evidence `runs/MSH-55.6/stages-v1`;
   - `OPERATIONS = dict(stack.OPERATIONS, **operations.standard(module))`;
   - `RULES` for confirmation (51.5% over 384 fresh pairs) and regression;
   - `promote`, which can stay unimplemented until a formal test is approved;
   - `DECISIONS` for every screen round and block.
   Start from `msh305.py`.
3. **Reserve openings** (a Batch job, since the identities need the native
   module in the image):
   - candidates: seeded legal starts (`families.random_start`) and fresh
     human lines, outside the ledger;
   - banks:
     - screen families: 4 candidates × up to 192 pairs at stage 1, common
       to all candidates;
     - fresh confirmation families;
     - regression families;
     - spares;
     - a self-play opening list, also outside every bank.
   - Balance the banks by source. Write the feasibility check (AGENTS.md)
     in the task first.
4. **Training benchmark at 1M** (stage 0 remainder, doc-2 section 6.5): C3
   CPU against one spot GPU, after a GPU quota check.
5. **Generate about 1M positions:**
   - F1 self-play at about 5,000 nodes per move (`stack` `generate`);
   - expected cost US$0.35–0.50 per million positions;
   - record yield, unique positions and the duplicate share.
6. **Fit A0, A1 and A2 on 1M, and A2 on the old 0.85M classical corpus**
   (doc-2 section 7, "architecture alone").
7. **Screen** the fits against F1 at 60+0.6 (`screen` rounds of 64 pairs, up
   to 192 pairs at stage 1).
8. **Coupling probe** (doc-2 section 5): F1 with its score × 0.85 and × 1.15
   against F1, up to 384 pairs each.
9. Then stage 2 under the same tranche, and gate 1 (doc-2 section 10), which
   needs John's decision for any further spending.

## 5. Known gaps

- The stages campaign module now packs the archived classical training and validation rows into 38-byte Chess records. The original source and split identities are in `datasets/classical-original/manifest.json` under `msh556_stages.STORE`.
- `msh556_stages.scaled` exports the 0.85 and 1.15 copies of F1 used for the score-scale probe. The parent model digest and both scale identities are in `reservation.json`. F1 remains the bundled evaluator.
- MSH-307 (Retire the format-1 Chess dataset generator) tracks retirement of the format-1 generator. The archived sparse reader and original-history judgments are used by the conversion and label-noise checks.
- **Controller environment.** The local submit and wait commands need
  `tools/experiments/requirements-controller.txt` (Pub/Sub). The learning
  `uv` environment lacks it. A separate virtual environment works.
- **macOS native build.** Building the native module on macOS needs maturin
  (`uv pip install ./native` from `tools/learning`), not plain `cargo build`.
  Linux image builds use cargo with `MSHOGI_REVISION`.
- MSH-135.1 (Standard Shogi Learned-Evaluation Pilot) completed S1. Shogi S2 needs separate approval.

## 6. Open questions for John

John, approve separate increments up to US$22 for formal qualification of candidate generation 10c5edd09bbf (model 0b519af78e92491197dca8bbbafe3564620a4de2604e5421f25c9d2114cf2b49) against F1 generation 36c869f30eae (bundled model b392c294f3829c2a636484d7d9526e1c3ae99e256d7a41af317ec72e4fced8dc), and US$6 for 384 classical regression pairs? Formal and regression remain unstarted. Ordered paired SPRT 0/+10 Elo, alpha=beta=.05, at least 30 pairs, same 60+0.6, 8 × Iowa C3-4s, two isolated slots each, up to 1,500 pairs, no peeking stop outside the ordered SPRT. At the observed US$0.01051/pair, 1,500 cost US$15.77, about 9.4 hours; the earlier 6-hour setting is insufficient for the complete maximum. Budget 12 hours for this formal job (US$20.23 at eight VMs throughout), US$0.75 identity audit and US$1.02 build/startup, overshoot and margin. Each individual game has the unchanged 500-ply/600-second runner cap. If wall time or spend stops a slow run before a boundary or the maximum, retain the ordered prefix as unfinished and resume only within approved funds. Read the ordered prefix before new pairs, record any already-started overshoot separately, and stop dispatch if the next unit can exceed its cap. H1 is required for qualification; H0 or no boundary by the maximum cannot qualify. The formal catalog has 906 played and 2,294 historically unplayed entries. Keep all reserved. Four old self-play prefix flags (1082,1154,1693,2582) and reservation-only index 958 await John’s disposition. Propose setting all five aside; the provisional upper bound is 2289 ({'legal': 1154, 'book': 568, 'human': 567}). The identity-only report preserves every original index in order. The confirm audit found no intersections with the formal bank. Certify the prospective bank against all training, held, previously played and newly confirmed roles and linked siblings before playing; bind the verified final bank digest and order to the separately approved formal plan. Keep the original relative order within legal, human and book strata and original source pattern for the maximum. Regression uses frozen classical generation 33cf3c461b847826f3b4b0eb22d36f503b0f2677680c6ab253bb9ef4e28b4dfe, verified executable e8b0a16d205ac60e22015f5c957ef5f667c1751ebccd80399f8596b761c19444; the generic classical switch executes the current binary, so the future runner must load and verify the actual frozen executable. The repaired 384-slot regression bank has 192 human plus 192 legal with zero intersections in the confirmation readback. Its own complete audit is pending. Reuse 60+0.6, two 192-pair blocks; 384 matches project US$4.04, allow US$6 total for audit, match and margin. Flag clear regression if the equal-source score plus 1.959964 standard errors is below 50%; otherwise record measured. F1 stays bundled pending separate product approval. The next research priority after qualification is the newly qualified supplier; no G2 training is included.
