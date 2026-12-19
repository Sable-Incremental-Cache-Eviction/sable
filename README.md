<p align="center">
  <img src="assets/sable.png" alt="Sable: Incremental Cache Eviction" width="500"/>
</p>

# Sable

Sable supports real-time rule updates in Open vSwitch (OVS) using Incremental View Maintenance (IVM).
It uses Feldera's [DBSP](https://github.com/feldera/feldera) ([paper](https://www.vldb.org/pvldb/vol16/p1601-budiu.pdf)) to implement the IVM operators. For each OpenFlow pipeline, Sable builds a circuit that processes only the *delta* of a rule update (the inserted or deleted rules) instead of recomputing the full forwarding state, and uses it to find the cached megaflows that an update invalidates.

Run the steps below in order; each one uses the output of the previous one. After installation, the full workflow takes about 45 minutes and 4 GB of disk on the machine below.

## Tested environment

We ran and verified every step of this README on this machine; the times given below come from it.

| | |
|---|---|
| Machine | KVM virtual machine |
| CPU | Intel Xeon Gold 6530, 32 vCPUs (2 sockets × 16 cores) |
| Memory | 128 GB |
| Disk | 491 GB |
| OS | Ubuntu 22.04.5 LTS, Linux 5.15 |
| Toolchain | Rust 1.83.0, GCC 11.4.0, conda with Python 3.10 |

## Pipelines and update patterns

Sable is evaluated on five OpenFlow pipelines, built from the Gigaflow (ASPLOS'25) rulesets. The rulesets, traffic traces and pipeline configurations live in the [rulesets](https://github.com/Sable-Incremental-Cache-Eviction/rulesets) repository, which Sable includes as a git submodule at `rulesets/`. Each pipeline has a configuration in `rulesets/configs/`, and the configuration's file name is the `config` value used by every command below:

| `config` | Pipeline | Tables |
|---|---|---|
| `pisces-l2l3-acl` | PISCES L2/L3 + ACL | 7 |
| `cord-ofdpa` | CORD OF-DPA | 10 |
| `openflow-ttp-l2l3-acl` | OpenFlow TTP L2/L3 + ACL | 8 |
| `antrea-ovs` | Antrea | 22 |
| `ovn-logical-switch` | OVN logical switch | 30 |

An **update pattern** says which rules of a pipeline are updated: how many, in which table, and how they are chosen. Every pipeline has these patterns:

| `update_pattern` | Kind | What it is |
|---|---|---|
| `security`, `pruning`, `recovery`, `elasticity`, `telemetry` | end-to-end evaluation | the five update scenarios of the paper's end-to-end evaluation |
| `benchmark_2percent`, `benchmark_4percent`, `benchmark_6percent`, `benchmark_8percent`, `benchmark_10percent` | update-size benchmark | updates of 2–10% of the pipeline's rules |
| `benchmark_cache_size_50K` | cache-size benchmark | a 10%-sized update set with 50K packets of traffic instead of 100K |

`ovn-logical-switch` also has `benchmark_skipped_tables_0`, `_1`, `_2`, `_3` and `_5` for the traversal benchmark, which applies the same number of updates at different tables of the pipeline.

That makes 60 `(config, update_pattern)` pairs. Each pattern's size, target table and selection strategy are in its config. All random choices are seeded (`params.seed: 2025`), so the datasets are the same on every machine.

## 1. Install prerequisites

These steps were tested on Ubuntu 22.04 (see [Tested environment](#tested-environment)). Other Linux distributions work with their equivalent packages.

### 1.1 System packages

A C toolchain (some Rust dependencies compile C code), `make`, `git` and `curl`:

```bash
sudo apt-get update
sudo apt-get install -y build-essential pkg-config git curl
```

### 1.2 Rust

Sable needs **Rust 1.83.0**, which [rust-toolchain.toml](rust-toolchain.toml) selects automatically inside the repository, and a **nightly** toolchain with `rustfmt`, which the circuit generator uses to format the code it writes. Install `rustup`, then both toolchains:

```bash
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y
source "$HOME/.cargo/env"

rustup toolchain install 1.83.0 --profile minimal
rustup toolchain install nightly --profile minimal --component rustfmt
```

Older Rust versions cannot build Feldera's DBSP 0.47. The pin applies only inside this repository, so your default toolchain elsewhere is unaffected.

### 1.3 Conda

Sable's Python tools run in a conda environment. If you do not have conda yet, install [Miniforge](https://github.com/conda-forge/miniforge), which uses the conda-forge channel only:

```bash
curl -fsSL -o /tmp/miniforge.sh \
  "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-$(uname)-$(uname -m).sh"
bash /tmp/miniforge.sh -b -p "$HOME/miniforge3"
source "$HOME/miniforge3/etc/profile.d/conda.sh"
```

If you already have Miniconda or Anaconda, you can use it instead (`source <your conda>/etc/profile.d/conda.sh`). Recent versions of those installers include Anaconda's `defaults` channels, and conda may then refuse to create environments until you accept Anaconda's Terms of Service (`CondaToSNonInteractiveError`). Sable needs only conda-forge packages, so either accept those terms yourself (`conda tos accept`) or use Miniforge.

## 2. Clone the repository and set up the environment

Clone Sable together with its `rulesets` submodule. Every later step reads the rulesets and configurations from `rulesets/`, so nothing works without it:

```bash
git clone --recurse-submodules https://github.com/Sable-Incremental-Cache-Eviction/sable.git
cd sable
```

If you cloned without `--recurse-submodules`, fetch the submodule now with `git submodule update --init`.

Then create the Python environment:

```bash
conda env create -f environment.yml    # creates the "sable" environment (about a minute, 0.5 GB)
conda activate sable
```

Check that everything is in place:

```bash
ls rulesets/configs               # five pipeline configurations
cargo --version                  # cargo 1.83.0 (inside the repository)
cargo +nightly fmt --version     # rustfmt ... -nightly
python -c "import yaml, box, jinja2, pydot, yaspin; print('python ok')"
dot -V                           # graphviz
```

In every new terminal, activate the environment and work from the repository root before running any command below:

```bash
source "$HOME/miniforge3/etc/profile.d/conda.sh"   # or your conda installation
source "$HOME/.cargo/env"                          # if cargo is not already on your PATH
conda activate sable
cd /path/to/sable
```

All `make` and `cargo` commands must run from the repository root, because the binaries resolve the dataset paths in the configs relative to the working directory.

## 3. Generate the datasets

The repository does not include the datasets. For each pipeline and update pattern, this step selects the update rules, writes the base ruleset and the update rulesets, converts them into the per-table CSVs the circuits read, and converts the traffic trace. All pipelines take about 1–2 minutes and 0.6 GB.

Generating the datasets for one pipeline, for all its update patterns:

```bash
make generate-pipebench-updates-for-sable config=pisces-l2l3-acl    # -> rulesets/updates/pisces/l2l3-acl/<pattern>/
make generate-pipebench-pipeline-for-sable config=pisces-l2l3-acl   # -> rulesets/generated/pisces/l2l3-acl/<pattern>/
```

The first target writes `base_ruleset.ovs`, `add_ruleset.ovs` and `delete_ruleset.ovs` for every pattern. The second writes one CSV per table and wildcard combination, `per_table_wcs.csv` (which describes them) and `traffic.csv`; it runs `generate-pipebench-rulesets-for-sable` and `generate-pipebench-traffic-for-sable`, which can also be run separately.

Generating the datasets for all pipelines:

```bash
make generate-pipebench-updates-and-pipeline-for-sable-all-configs
```

Inspecting the source rulesets (optional):

```bash
make show-original-pipebench-rulesets pipeline=pisces/l2l3-acl table=4   # rules per table, and the rules of table 4
make show-updatable-rules-for-sable config=pisces-l2l3-acl              # rules eligible as updates, per table
```

To start over, `make clean-generated-rulesets` deletes all generated datasets.

## 4. Generate the Rust circuits

Each `(config, update_pattern)` pair gets its own circuit, `src/circuits/<config>_<pattern>.rs`, and its own binary, `src/bin/<config>-<pattern>.rs`. The generator ([sable-generator/](sable-generator/), Jinja2 templates) reads the datasets from step 3 to shape each circuit, so step 3 must have run.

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

Regenerate after changing a config or a template. `make clean-sable-code` deletes the generated code.

## 5. Build

```bash
cargo build --release
```

This compiles all 60 binaries in about 3 minutes and uses 2.5 GB in `target/`. On the first build cargo also downloads Feldera's DBSP, pinned in [Cargo.toml](Cargo.toml) to the `v0.47.0` commit (about 210 MB, cached in `~/.cargo/git/`), and about 440 crates; the committed [Cargo.lock](Cargo.lock) pins their versions. To build one binary only: `make build config=pisces-l2l3-acl update_pattern=security`.

`make run` (next steps) also builds when needed, but its compiler output would then end up in the run log, so build first.

## 6. Run the end-to-end evaluations

An experiment is two commands: `make run` loads the base ruleset and traffic, inserts the update rules, deletes them again, and saves a profile of the circuit after each step; `make sable-timing-profile` then extracts the time to update (TTU) from those profiles. A run takes a few seconds; the timing extraction takes 20–55 seconds.

Running a single end-to-end evaluation on a pipeline:

```bash
make run config=pisces-l2l3-acl update_pattern=security                    # -> results/sable-pisces-l2l3-acl-security.log
make sable-timing-profile config=pisces-l2l3-acl update_pattern=security   # -> results/timing-pisces-l2l3-acl-security.log
```

`make run` pipes its output through `tee`, so its exit code does not show failures. A complete run log ends with `Final circuit graph profile after delete updates saved to: ...`.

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

The benchmarks run exactly like the end-to-end evaluations, with the benchmark patterns.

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

Running everything in steps 6 and 7 at once: `make run-all-sable-experiments` runs and profiles every pipeline with the five end-to-end evaluations and the update-size and cache-size benchmarks (55 experiments). It does not include the traversal benchmark; run that loop separately. To redo only the timing extraction for those 55 runs: `make sable-timing-profiles-all-configs`.

## 8. Read the results

Each experiment leaves two logs in `results/`:

- **`sable-<config>-<pattern>.log`**, the run. Key lines:
  - `Number of megaflows in the output = ...`: megaflows cached for the base traffic.
  - `[Unified] Number of megaflow updates after rule insertions = ...`: megaflows the update invalidates.
  - `>>> Early Eviction: T<n> output callback triggered! Batch size: ...`: megaflows evicted early, at the last table that receives updates.
  - `Time taken for ... step ...`: wall-clock time of each step.
- **`timing-<config>-<pattern>.log`**, the timings:
  - `Time-to-Update (TTU) for insertions` / `for deletions` / `Average ...`: the full circuit.
  - the same three lines `... with early evictions`: the circuit up to the early-eviction table, which is when the invalidated megaflows are known.

TTU depends on the hardware, so compare timings only within one machine and only from release builds. Megaflow counts depend only on the datasets.

The companion [ggplots](https://github.com/Sable-Incremental-Cache-Eviction/ggplots) repository turns these logs into the paper's figures.

## Other tools

```bash
make sable-timing-profile-to-pdf config=pisces-l2l3-acl update_pattern=security   # render a run's profile graphs (timing-profiles/) to PDF
make show-pipeline config=pisces-l2l3-acl                                         # pipeline DAG -> pipeline-dots/
make run-debug config=pisces-l2l3-acl update_pattern=security                     # debug build, ~10x slower; for correctness only
make help                                                                         # every target, with its arguments
```

Cleaning up: `make clean-results` (logs), `make clean-timing-profiles`, `make clean-sable-code`, `make clean-generated-rulesets`, `make clean` (all build artifacts) and `make clean-debug` (debug build only).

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
src/
  types.rs, data_loader.rs, lib.rs   hand-written core: data types, CSV/config loading, module wiring
  circuits/, bin/                    generated circuits and binaries (step 4; gitignored)
sable-generator/                     circuit code generator (Python + Jinja2 templates)
rule-generator/                      dataset generators (step 3)
rulesets/                            git submodule: the rulesets repository
  configs/                           pipeline definitions
  gigaflow/                          source rulesets and traffic (Gigaflow, ASPLOS'25)
  updates/, generated/               generated datasets (step 3; gitignored in the submodule)
get_sable_timing.py                  TTU extraction from the profiles
show_pipeline.py                     pipeline DAG rendering
results/, timing-profiles/, pipeline-dots/   outputs (gitignored)
```

## License

Sable is licensed under the [Apache License, Version 2.0](LICENSE).
