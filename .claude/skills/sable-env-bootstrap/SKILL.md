---
name: sable-env-bootstrap
description: Bring up Sable end-to-end on a fresh machine or checkout - the rulesets submodule, Rust, conda, datasets, build, first run. Use when nothing works yet, when setting up a new box, or when you need the correct order of setup steps.
---

# Sable: bootstrapping from scratch

The setup order matters, because the pieces depend on each other:

```
rulesets submodule ──> everything below reads rulesets/configs and rulesets/gigaflow
Rust 1.83  ──> build (cargo fetches Feldera's DBSP, pinned by Cargo.toml + Cargo.lock)
conda env  ──> datasets ─> circuit codegen ─> run ─> timing profile
                   ^                              (codegen reads dataset CSVs)
```

Each step below has a dedicated skill with the detail and the failure modes.

## Placeholders used in these skills

| Placeholder | Meaning |
|---|---|
| `<sable>` | this repository |
| `<miniconda>` | the conda installation |

The conda env is `sable` (python 3.10). rustup lives in `~/.cargo`; the repo is
pinned to Rust **1.83.0** whatever the global default is.

## The activation preamble

Prefix every session and every script with this. Most "it's broken" reports are
a missing line here.

```bash
source <miniconda>/etc/profile.d/conda.sh
conda activate sable
export PATH="$HOME/.cargo/bin:$PATH"
cd <sable>
```

## Steps

**0. The rulesets submodule** — do this before anything else

`rulesets/` is a git submodule ([rulesets](https://github.com/Sable-Incremental-Cache-Eviction/rulesets)) with the pipeline configurations
and source rulesets. Clone with it, or fetch it into an existing checkout:

```bash
git clone --recurse-submodules https://github.com/Sable-Incremental-Cache-Eviction/sable.git
# or, in an existing checkout:
git submodule update --init
ls rulesets/configs    # five pipeline configurations
```

**1. Rust** → `sable-rust-toolchain`

Needs 1.83.0 (1.70 cannot build Feldera's DBSP — two hard failures, documented there) plus
`nightly` for `cargo +nightly fmt`. `rust-toolchain.toml` pins 1.83 to this repo
only, so a different global default is fine.

**2. Feldera's DBSP** → `sable-dbsp-dependency`

Nothing to do by hand: `Cargo.toml` pins Feldera's DBSP as a git dependency on
[feldera/feldera](https://github.com/feldera/feldera) (`v0.47.0` commit), and cargo fetches it on the first build. Keep the
committed `Cargo.lock` — without it dependency resolution breaks.

**3. Python** → `sable-python-env`

Conda env `sable` from **conda-forge only** (avoids Anaconda's ToS gate):
pyyaml, python-box, jinja2, pydot, yaspin, graphviz. Or `conda env create -f environment.yml`.

**4. Datasets** → `sable-generate-datasets`

```bash
make generate-pipebench-updates-and-pipeline-for-sable-all-configs
```
~600 MB, a few minutes, 60 `(config, pattern)` datasets.

**5. Circuits** → `sable-generate-circuits` — mandatory: the 60 circuits and
binaries are generated (`make sable-generate-code-all-configs`) and gitignored.

**6. Build and run** → `sable-run-experiments`

```bash
cargo build --release --bins                                   # ~90 s
make run config=pisces-l2l3-acl update_pattern=security
make sable-timing-profile config=pisces-l2l3-acl update_pattern=security
```

## Paths

Nothing in the repository is tied to a particular machine. All paths in the
pipeline configs are relative to the repository root:

- The **Python** tools resolve them against the repository root, which
  `utils.parse_yml_config` derives from the location of `utils.py`.
- The **Rust** binaries read `params.build.*.path` verbatim and resolve them
  relative to CWD — which is why every cargo/make invocation must run from the
  repo root.

## Smoke test

```bash
cargo --version                          # 1.83.0 inside the repo
python -c "import yaml, box, jinja2, pydot, yaspin; print('py ok')"
dot -V
head -3 Cargo.lock                       # version = 4
make run config=pisces-l2l3-acl update_pattern=security
```

A good run ends with `Final circuit graph profile after delete updates saved to: ...`.

## What is and is not in git

| Status | Files |
|---|---|
| committed | `Cargo.lock`; `rulesets/` as a submodule (configs and the Gigaflow inputs, 63 MB) |
| gitignored | the generated `*.rs` in `src/bin/` and `src/circuits/`; everything in `rulesets/updates/` and `rulesets/generated/` (ignored by the submodule's own `.gitignore`), `results/`, `timing-profiles/` and `pipeline-dots/` (each of these directories is kept by a tracked `.gitkeep`); `target/` |

So a fresh clone has the raw data and the code, but **none** of the derived
datasets — step 4 is mandatory.

## Related

`sable-rust-toolchain`, `sable-dbsp-dependency`, `sable-python-env`,
`sable-generate-datasets`, `sable-generate-circuits`, `sable-run-experiments`.
