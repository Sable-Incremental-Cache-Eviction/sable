# CLAUDE.md

This file provides guidance to coding agents (claude, codex, opencode, etc.) when working with code in this repository.

## What Is Sable?

Sable implements real-time Openflow rule updates in Open vSwitch (OVS) using **Incremental View Maintenance (IVM)** via Feldera's [DBSP](https://github.com/feldera/feldera) ([paper](https://www.vldb.org/pvldb/vol16/p1601-budiu.pdf)). The key idea: rather than recomputing the full forwarding state on each rule change, Sable maintains one circuit per pipeline, built on Feldera's DBSP, that processes only the *delta* — inserted or deleted rules — incrementally.

## Skills

Detailed procedures live in `.claude/skills/`. Read the relevant one before acting; they carry the failure modes and the exact commands.

| Skill | Use it for |
|---|---|
| `sable-env-bootstrap` | fresh machine/checkout, setup order, smoke test |
| `sable-rust-toolchain` | installing Rust, version pinning, why 1.70 cannot work |
| `sable-dbsp-dependency` | the pinned git dependency on Feldera's DBSP, the committed `Cargo.lock` |
| `sable-python-env` | the `sable` conda env, Anaconda ToS gate |
| `sable-generate-datasets` | building `rulesets/updates/` + `rulesets/generated/` inside the submodule, seeding and determinism |
| `sable-generate-circuits` | regenerating `src/circuits/` + `src/bin/` from templates |
| `sable-run-experiments` | running the artifact, timing profiles, reading TTU |
| `no-ai-slop` | editing prose (README, docs, skills) to remove AI-writing patterns; from [petergyang/no-ai-slop](https://github.com/petergyang/no-ai-slop), MIT |
| `technical-writing` | writing and revising READMEs, docs and skills: concise, direct technical prose; use together with `no-ai-slop` |

## First: the rulesets submodule

`rulesets/` is a git submodule ([rulesets](https://github.com/Sable-Incremental-Cache-Eviction/rulesets)) holding the pipeline configurations and source rulesets. Before anything else, make sure it is checked out:

```bash
git submodule update --init        # or clone with: git clone --recurse-submodules ...
ls rulesets/configs                # five pipeline configurations
```

## Session preamble

Nothing works without all of this. Most breakage is a missing line here. Substitute your own install locations:

```bash
source <miniconda>/etc/profile.d/conda.sh   # conda env created from environment.yml
conda activate sable
export PATH="$HOME/.cargo/bin:$PATH"        # rustup
cd <path to this repo>
```

Always run make/cargo **from the repo root** — the Rust side resolves config paths relative to CWD.

## Environment

| Component | Setup |
|---|---|
| Feldera's DBSP | git dependency on [feldera/feldera](https://github.com/feldera/feldera) at the `v0.47.0` commit (`20d4ba570b29…`), fetched by cargo; the committed `Cargo.lock` is derived from Feldera's |
| Python | conda env `sable` from `environment.yml` (conda-forge only) |
| Rust | pinned to **1.83.0** via `rust-toolchain.toml`, whatever the machine's `rustup default` is; `nightly` + rustfmt for `fmt` and code generation |

**Rust 1.70 cannot build Sable.** The `Cargo.lock` from Feldera's DBSP is v4 (needs cargo ≥1.78) and its transitive deps are edition-2024. Do not "fix" this by deleting `Cargo.lock` — that makes it worse. See `sable-rust-toolchain`.

## Workflow: Data → Code → Build → Run → Profile

Order matters; each step consumes the previous one's output.

**0. Datasets** (mandatory on a fresh clone — these dirs are gitignored):
```bash
make generate-pipebench-updates-for-sable config=pisces-l2l3-acl    # base/add/delete split
make generate-pipebench-pipeline-for-sable config=pisces-l2l3-acl   # per-table CSVs + traffic
# or, everything: make generate-pipebench-updates-and-pipeline-for-sable-all-configs
```

**1. Generate Rust code** (mandatory on a fresh clone — `src/circuits/` and `src/bin/` are generated and gitignored; rerun after editing a YAML or a `.j2` template). Reads `per_table_wcs.csv`, so step 0 must have run:
```bash
make sable-generate-code config=pisces-l2l3-acl update_pattern=security
# or, all 60 circuits + binaries: make sable-generate-code-all-configs
```

**2. Build and run** (release required for meaningful numbers):
```bash
make run config=pisces-l2l3-acl update_pattern=security
# -> results/sable-<config>-<pattern>.log + timing-profiles/.../*.dot
```

**3. Timing profiles** (requires a completed `make run`):
```bash
make sable-timing-profile config=pisces-l2l3-acl update_pattern=security
# -> results/timing-<config>-<pattern>.log, containing the TTU numbers
```

Debug builds (`make run-debug`) are ~10x slower and only useful for correctness checking — never quote their timings.

## Available Configs and Update Patterns

**Pipeline configs** (in `rulesets/configs/`): `pisces-l2l3-acl` (7 tables), `cord-ofdpa` (10), `openflow-ttp-l2l3-acl` (8), `antrea-ovs` (22), `ovn-logical-switch` (30)

**Update patterns**: `security`, `pruning`, `recovery`, `elasticity`, `telemetry`, `benchmark_2percent` through `benchmark_10percent`, `benchmark_cache_size_50K`; ovn additionally has `benchmark_skipped_tables_0..3` and `benchmark_skipped_tables_5`. 60 `(config, pattern)` pairs total.

Each YAML config defines the pipeline's table topology (`tables`, `dag_adjacency`, `traversals`), which tables are updatable (`update_strategies`), and per-pattern sizes and strategies (`update_patterns`).

## Code Architecture

```
sable/
├── src/
│   ├── types.rs                    # Core data types: Rule, Packet, Match, Action, etc. (all derive the traits that Feldera's DBSP requires)
│   ├── data_loader.rs              # Config/Args structs (serde YAML), CSV readers for rules and traffic
│   ├── lib.rs                      # Re-exports the circuits module (auto-included via build.rs at compile time)
│   ├── circuits/                   # Auto-generated circuit implementations built on Feldera's DBSP (snake_case filenames)
│   └── bin/                        # Auto-generated binary entry points (kebab-case, one per config+pattern)
├── sable-generator/                # Python code generator (Jinja2 templates → Rust)
│   ├── sable_gen.py                # Generates one circuit + bin for a single config+pattern
│   ├── sable_gen_all.py            # Generates all patterns for a config
│   ├── sable_circuit_gen.py        # Circuit build_* function generation
│   ├── sable_main_gen.py           # main() function generation
│   └── templates/                  # Jinja2 templates
├── rule-generator/                 # Python tools for processing Gigaflow rulesets into Sable CSV format
├── rulesets/                       # Git submodule (the rulesets repository)
│   ├── configs/                    # YAML pipeline definitions (the source of truth)
│   ├── gigaflow/                   # Raw Gigaflow ASPLOS '25 rulesets (input)
│   ├── generated/                  # Converted CSVs for rules + traffic (gitignored)
│   └── updates/                    # Split update/base rulesets (gitignored)
├── build.rs                        # Scans src/circuits/ at build time, emits pub mod declarations into OUT_DIR
├── environment.yml                 # Conda spec for the `sable` env
└── rust-toolchain.toml             # Pins Rust 1.83.0 for this repo only
```

Circuit files are snake_case because `build.rs` turns filenames into Rust module names; binaries are kebab-case because cargo derives `--bin` targets from filenames. Nothing needs hand-registration in `lib.rs` or `Cargo.toml`.

## The Circuit Pattern (Feldera's DBSP)

Each generated circuit file exports a single `build_<name>_circuit()` function that wires together operators from Feldera's DBSP. The function signature returns `ZSetHandle`/`IndexedZSetHandle` input handles (one per table wildcard combination, named `T<n> WC<m>`) and `OutputHandle<OrdZSet<Packet>>` output handles. The main binary feeds rules and traffic into these handles step-by-step (`INSERT`/`DELETE` weights = `+1`/`-1`) and calls `circuit.step()` for each update batch.

A "wildcard" (`wc`) is a distinct combination of matched fields within one table; each becomes its own input handle. `per_table_wcs.csv` records them and is what the code generator reads to shape the circuit.

## Results

`make run` writes `results/sable-<config>-<pattern>.log`; `make sable-timing-profile` writes `results/timing-<config>-<pattern>.log`.

- **TTU timings are hardware-dependent.** Compare them only within one machine, and only from release builds.
- **Dataset generation is deterministic.** Every random choice (which rules become updates, rule IDs, packet IDs) is seeded by `params.seed` (2025), so regenerating gives byte-identical files on any machine, independent of `PYTHONHASHSEED`. Keep the seed unchanged to get the same datasets.
- **The generators iterate update patterns in YAML order** (`update_patterns` in the config). All patterns draw from one seeded random stream, so reordering, adding, removing or resizing a pattern changes the data of every pattern after it.
- Leftover directories in `rulesets/updates/` from removed patterns are ignored (only patterns in the YAML are processed); `make clean-generated-rulesets` before regenerating keeps the tree tidy.

Plotting code for these logs lives in the companion [ggplots](https://github.com/Sable-Incremental-Cache-Eviction/ggplots) repository; there is no plotting code here.

## Misc Commands

```bash
make format          # cargo +nightly fmt (nightly required)
make loc             # tokei line counts (needs tokei)
make show-pipeline config=pisces-l2l3-acl   # visualize DAG -> pipeline-dots/
make clean-sable-code                        # remove src/circuits/* and src/bin/*
make clean-results                           # remove results/*.log
make clean-generated-rulesets                # remove rulesets/{updates,generated}/*
```

## Gotchas

- `run-all-sable-experiments` skips the ovn `benchmark_skipped_tables_*` patterns, and no sweep target stops on failure — check logs, not exit codes.
- Config paths are relative to the repository root. The Python tools resolve them against the root derived from `utils.py`'s location; Rust reads `params.build.*.path` verbatim relative to CWD, so run from the repo root.
