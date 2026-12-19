<p align="center">
  <img src="assets/sable-delta-logo.png" alt="Sable: Incremental Cache Eviction" width="360"/>
</p>

# Sable

Sable supports real-time rule updates in Open vSwitch (OVS) using Incremental View Maintenance (IVM), implemented with Feldera's [DBSP](https://github.com/feldera/feldera) ([paper](https://www.vldb.org/pvldb/vol16/p1601-budiu.pdf)). For each Openflow pipeline, Sable builds a circuit that processes only the *delta* of a rule update (the inserted or deleted rules) instead of recomputing the full forwarding state, and uses it to find the cached megaflows that the update invalidates.

Each step below uses the output of the previous one, so run them in order. After installation, the full workflow takes about 45 minutes and 4 GB of disk.

## Tested environment

We verified all steps on the following machine and report the corresponding runtimes below.

| Component | Specification |
|---|---|
| CPU | Intel Xeon Gold 6530 @ 2.1 GHz, 32 CPU cores (2 sockets × 16 cores) |
| Memory | 128 GB |
| OS | Ubuntu 22.04.5 LTS, Linux 5.15 |
| Toolchain | Rust 1.83.0, GCC 11.4.0, conda with Python 3.10 |

## Pipelines and update patterns

Sable is evaluated on five Openflow pipelines built from the Gigaflow (ASPLOS'25) rulesets. The rulesets, traffic traces and pipeline configurations are in the [rulesets](https://github.com/Sable-Incremental-Cache-Eviction/rulesets) repository, which Sable includes as a git submodule at `rulesets/`. Each pipeline has a configuration in `rulesets/configs/`, whose file name is the `config` value in the commands below:

| `config` | Pipeline | Tables |
|---|---|---|
| `pisces-l2l3-acl` | PISCES L2/L3 + ACL | 7 |
| `cord-ofdpa` | CORD OF-DPA | 10 |
| `openflow-ttp-l2l3-acl` | Openflow TTP L2/L3 + ACL | 8 |
| `antrea-ovs` | Antrea | 22 |
| `ovn-logical-switch` | OVN logical switch | 30 |

An **update pattern** specifies which rules of a pipeline are updated: how many, in which table, and how they are selected. Every pipeline has the following patterns:

| `update_pattern` | Kind | Description |
|---|---|---|
| `security`, `pruning`, `recovery`, `elasticity`, `telemetry` | end-to-end evaluation | the five update patterns of the paper's end-to-end evaluation |
| `benchmark_2percent`, `benchmark_4percent`, `benchmark_6percent`, `benchmark_8percent`, `benchmark_10percent` | update-size benchmark | updates of 2–10% of the pipeline's rules |
| `benchmark_cache_size_50K` | cache-size benchmark | a 10%-sized update set with 50K packets of traffic instead of 100K |

`ovn-logical-switch` also has `benchmark_skipped_tables_0`, `_1`, `_2`, `_3` and `_5` for the traversal benchmark, which applies the same number of updates at different tables.

This gives 60 `(config, update_pattern)` pairs. Each config defines its patterns' size, target table and selection strategy. All random choices use a fixed seed (`params.seed: 2025`), so the datasets are identical on every machine.

## 1. Install prerequisites

The instructions are for Ubuntu 22.04. Other Linux distributions need the equivalent packages.

### 1.1 System packages

Some Rust dependencies compile C code, so install a C toolchain along with `make`, `git` and `curl`:

```bash
sudo apt-get update
sudo apt-get install -y build-essential pkg-config git curl
```

### 1.2 Rust

Sable requires **Rust 1.83.0**, which [rust-toolchain.toml](rust-toolchain.toml) selects automatically inside the repository. The circuit generator also needs a **nightly** toolchain with `rustfmt` to format the code it writes. Install `rustup` and both toolchains:

```bash
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
source "$HOME/.cargo/env"

rustup toolchain install 1.83.0 --profile minimal
rustup toolchain install nightly --profile minimal --component rustfmt
```

Older Rust versions cannot build Feldera's DBSP 0.47. The pin applies only inside this repository and leaves your default toolchain unchanged.

### 1.3 Conda

Sable's Python tools run in a conda environment. Install [Miniforge](https://github.com/conda-forge/miniforge) if conda is not already installed:

```bash
curl -fsSL -o /tmp/miniforge.sh \
  "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-$(uname)-$(uname -m).sh"
bash /tmp/miniforge.sh -b -p "$HOME/miniforge3"
source "$HOME/miniforge3/etc/profile.d/conda.sh"
```

Miniconda and Anaconda also work (`source <your conda>/etc/profile.d/conda.sh`), but recent versions include Anaconda's `defaults` channels and may refuse to create environments until you accept Anaconda's Terms of Service (`CondaToSNonInteractiveError`). Sable needs only conda-forge packages, so either run `conda tos accept` or use Miniforge.

## 2. Clone the repository and set up the environment

Clone Sable with its `rulesets` submodule, which every later step reads:

```bash
git clone --recurse-submodules https://github.com/Sable-Incremental-Cache-Eviction/sable.git
cd sable
```

For an existing clone, fetch the submodule with `git submodule update --init`.

Create the Python environment:

```bash
conda env create -f environment.yml    # creates the "sable" environment (about a minute, 0.3 GB)
conda activate sable
```

Verify the setup:

```bash
ls rulesets/configs               # five pipeline configurations
cargo --version                  # cargo 1.83.0 (inside the repository)
cargo +nightly fmt --version     # rustfmt ... -nightly
python -c "import yaml, box, jinja2, pydot, yaspin; print('python ok')"
dot -V                           # graphviz
```

In each new terminal, activate the environment and change to the repository root:

```bash
source "$HOME/miniforge3/etc/profile.d/conda.sh"   # or your conda installation
source "$HOME/.cargo/env"                          # if cargo is not already on your PATH
conda activate sable
cd /path/to/sable
```

Run all `make` and `cargo` commands from the repository root. The binaries resolve the dataset paths in the configs relative to the working directory.

## 3. Generate the datasets

For each pipeline and update pattern, this step selects the update rules, writes the base and update rulesets, converts them into the per-table CSVs that the circuits read, and converts the traffic trace. Generating the datasets for all pipelines takes 1–2 minutes and 0.6 GB.

Generating the datasets for one pipeline, for all its update patterns:

```bash
make generate-pipebench-updates-for-sable config=pisces-l2l3-acl    # -> rulesets/updates/pisces/l2l3-acl/<pattern>/
make generate-pipebench-pipeline-for-sable config=pisces-l2l3-acl   # -> rulesets/generated/pisces/l2l3-acl/<pattern>/
```

The first target writes `base_ruleset.ovs`, `add_ruleset.ovs` and `delete_ruleset.ovs` for every pattern. The second writes one CSV per table and wildcard combination, `per_table_wcs.csv` listing those combinations, and `traffic.csv`. It runs `generate-pipebench-rulesets-for-sable` and `generate-pipebench-traffic-for-sable`, which can also be run separately.

Generating the datasets for all pipelines:

```bash
make generate-pipebench-updates-and-pipeline-for-sable-all-configs
```

Inspecting the source rulesets (optional):

```bash
make show-original-pipebench-rulesets pipeline=pisces/l2l3-acl table=4   # rules per table, and the rules of table 4
make show-updatable-rules-for-sable config=pisces-l2l3-acl              # rules eligible as updates, per table
```

`make clean-generated-rulesets` deletes all generated datasets.

## 4. Generate the Rust circuits

Each `(config, update_pattern)` pair has its own circuit, `src/circuits/<config>_<pattern>.rs`, and binary, `src/bin/<config>-<pattern>.rs`. The generator ([sable-generator/](sable-generator/), Jinja2 templates) shapes each circuit from the datasets of step 3.

Generating the circuit for a single update pattern of a pipeline:

```bash
make sable-generate-code config=pisces-l2l3-acl update_pattern=security
```

Generating the circuits for all update patterns of a pipeline:

```bash
make sable-generate-code-full-configuration config=pisces-l2l3-acl
```

Generating the circuits for all pipelines (60 circuits and binaries, about a minute):

```bash
make sable-generate-code-all-configs
```

Regenerate the code after changing a config or a template. `make clean-sable-code` deletes it.

## 5. Build

```bash
cargo build --release
```

This compiles all 60 binaries in about 3 minutes and uses 2.5 GB in `target/`. The first build also downloads Feldera's DBSP, pinned in [Cargo.toml](Cargo.toml) to the `v0.47.0` commit (about 210 MB, cached in `~/.cargo/git/`), and about 370 crates from crates.io, whose versions the committed [Cargo.lock](Cargo.lock) pins. To build a single binary, run `make build config=pisces-l2l3-acl update_pattern=security`.

`make run` also builds when needed, but the compiler output then ends up in the run log.

## 6. Run the end-to-end evaluations

Each experiment has two steps. `make run` loads the base ruleset and traffic, inserts the update rules, deletes them again, and saves a profile of the circuit after each step. `make sable-timing-profile` then extracts the time to update (TTU) from those profiles. A run takes a few seconds and the timing extraction 20–55 seconds.

Running a single end-to-end evaluation on a pipeline:

```bash
make run config=pisces-l2l3-acl update_pattern=security                    # -> results/sable-pisces-l2l3-acl-security.log
make sable-timing-profile config=pisces-l2l3-acl update_pattern=security   # -> results/timing-pisces-l2l3-acl-security.log
```

`make run` pipes its output through `tee`, so its exit code does not reflect failures. A complete run log ends with `Final circuit graph profile after delete updates saved to: ...`.

Running all five end-to-end evaluations on a pipeline:

```bash
for pattern in security pruning recovery elasticity telemetry; do
  make run config=pisces-l2l3-acl update_pattern=$pattern
  make sable-timing-profile config=pisces-l2l3-acl update_pattern=$pattern
done
```

Running all five end-to-end evaluations on all pipelines (25 experiments, about 15 minutes):

```bash
for config in pisces-l2l3-acl cord-ofdpa openflow-ttp-l2l3-acl antrea-ovs ovn-logical-switch; do
  for pattern in security pruning recovery elasticity telemetry; do
    make run config=$config update_pattern=$pattern
    make sable-timing-profile config=$config update_pattern=$pattern
  done
done
```

## 7. Run the benchmarks

The benchmarks run the same way as the end-to-end evaluations, with the benchmark patterns.

Running a single benchmark on a pipeline:

```bash
make run config=pisces-l2l3-acl update_pattern=benchmark_2percent
make sable-timing-profile config=pisces-l2l3-acl update_pattern=benchmark_2percent
```

Running the update-size and cache-size benchmarks on a pipeline:

```bash
for pattern in benchmark_2percent benchmark_4percent benchmark_6percent benchmark_8percent \
               benchmark_10percent benchmark_cache_size_50K; do
  make run config=pisces-l2l3-acl update_pattern=$pattern
  make sable-timing-profile config=pisces-l2l3-acl update_pattern=$pattern
done
```

Running the update-size and cache-size benchmarks on all pipelines (30 experiments, about 20 minutes):

```bash
for config in pisces-l2l3-acl cord-ofdpa openflow-ttp-l2l3-acl antrea-ovs ovn-logical-switch; do
  for pattern in benchmark_2percent benchmark_4percent benchmark_6percent benchmark_8percent \
                 benchmark_10percent benchmark_cache_size_50K; do
    make run config=$config update_pattern=$pattern
    make sable-timing-profile config=$config update_pattern=$pattern
  done
done
```

Running the traversal benchmark (`ovn-logical-switch` only, 5 experiments):

```bash
for pattern in benchmark_skipped_tables_0 benchmark_skipped_tables_1 benchmark_skipped_tables_2 \
               benchmark_skipped_tables_3 benchmark_skipped_tables_5; do
  make run config=ovn-logical-switch update_pattern=$pattern
  make sable-timing-profile config=ovn-logical-switch update_pattern=$pattern
done
```

`make run-all-sable-experiments` runs and profiles all pipelines with the five end-to-end evaluations and the update-size and cache-size benchmarks (55 experiments), but not the traversal benchmark. `make sable-timing-profiles-all-configs` repeats only the timing extraction for those 55 runs.

## 8. Read the results

Each experiment writes two logs to `results/`:

- **`sable-<config>-<pattern>.log`**, the run. Key lines:
  - `Number of megaflows in the output = ...`: megaflows cached for the base traffic.
  - `[Unified] Number of megaflow updates after rule insertions = ...`: megaflows the update invalidates.
  - `>>> Early Eviction: T<n> output callback triggered! Batch size: ...`: megaflows evicted early, at the last table that receives updates.
  - `Time taken for ... step ...`: wall-clock time of each step.
- **`timing-<config>-<pattern>.log`**, the timings:
  - `Time-to-Update (TTU) for insertions` / `for deletions` / `Average ...`: the full circuit.
  - the same three lines `... with early evictions`: the circuit up to the early-eviction table, where the invalidated megaflows are known.

TTU depends on the hardware, so compare timings only within one machine and only from release builds. Megaflow counts depend only on the datasets.

The [ggplots](https://github.com/Sable-Incremental-Cache-Eviction/ggplots) repository plots the paper's figures from these logs.

## Other tools

```bash
make sable-timing-profile-to-pdf config=pisces-l2l3-acl update_pattern=security   # render a run's profile graphs (timing-profiles/) to PDF
make show-pipeline config=pisces-l2l3-acl                                         # pipeline DAG -> pipeline-dots/
make run-debug config=pisces-l2l3-acl update_pattern=security                     # debug build, ~10x slower; for correctness only
make help                                                                         # every target, with its arguments
```

Cleanup targets: `make clean-results` (logs), `make clean-timing-profiles`, `make clean-sable-code`, `make clean-generated-rulesets`, `make clean` (all build artifacts) and `make clean-debug` (debug build only).

## Troubleshooting

| Symptom | Fix |
|---|---|
| `cargo: command not found` | `source "$HOME/.cargo/env"` |
| `cargo --version` inside the repository is not 1.83.0, or `toolchain '1.83.0' is not installed` | `rustup toolchain install 1.83.0 --profile minimal` |
| code generation fails calling `cargo +nightly fmt` | `rustup toolchain install nightly --profile minimal --component rustfmt` |
| `ModuleNotFoundError` (yaml, box, jinja2, pydot) | `conda activate sable` |
| `CondaToSNonInteractiveError` when creating the environment | see [1.3 Conda](#13-conda) |
| `no bin target named ...` | generate the circuit (step 4), then build (step 5) |
| `No such file or directory: .../rulesets/configs/...`, or `rulesets/` is empty | fetch the submodule: `git submodule update --init` |
| `Failed to open .../t<N>_wc<M>.csv` or `per_table_wcs.csv` not found | generate the datasets (step 3) |
| edition-2024 errors while building | `Cargo.lock` was deleted or regenerated: `git checkout Cargo.lock` |
| `IndexError` in `get_sable_timing.py` | the run did not finish; rerun `make run` for that pair |

## Repository layout

```
sable/
├── src/                            # Rust crate
│   ├── types.rs                    # Data types
│   ├── data_loader.rs              # CSV and config loading
│   ├── lib.rs                      # Module wiring
│   ├── circuits/                   # Generated circuits (step 4; gitignored)
│   └── bin/                        # Generated binary entry points (step 4; gitignored)
├── sable-generator/                # Circuit code generator (Python and Jinja2 templates)
├── rule-generator/                 # Dataset generators (step 3)
├── rulesets/                       # Submodule: rulesets, traffic and pipeline configurations
│   ├── configs/                    # Pipeline definitions
│   ├── gigaflow/                   # Source rulesets and traffic (Gigaflow, ASPLOS '25)
│   ├── updates/                    # Update and base rulesets (step 3; gitignored)
│   └── generated/                  # Per-table CSVs and traffic (step 3; gitignored)
├── results/                        # Run and timing logs (gitignored)
├── timing-profiles/                # Timing profiles (gitignored)
├── pipeline-dots/                  # Pipeline DAG renderings (gitignored)
├── assets/                         # Logo
├── .claude/                        # Agent skills (.agents/ links here)
├── get_sable_timing.py             # TTU extraction from the profiles
├── show_pipeline.py                # Pipeline DAG rendering
├── utils.py                        # Config loading shared by the Python tools
└── README.md, CLAUDE.md, LICENSE, Makefile, Cargo.toml, Cargo.lock, environment.yml
```

## Reference

Please cite this paper when using Sable:

```bibtex
@inproceedings{zulfiqar2027sable,
    title = {{Incremental Cache Eviction for Modern vSwitches}},
    author = {Zulfiqar, Annus and Pfaff, Ben and Antichi, Gianni and Shahbaz, Muhammad},
    booktitle = {USENIX NSDI},
    year = {2027},
}
```

## License

Sable is licensed under the [Apache License, Version 2.0](LICENSE).
