---
name: sable-run-experiments
description: Build and run Sable experiments, produce timing profiles, and read the Time-to-Update numbers out of the logs. Use when asked to run the artifact, reproduce results, benchmark a pipeline, or interpret results/ logs. Includes how far results reproduce against the archived SIGCOMM run.
---

# Sable: running experiments

## Prerequisites

All three, or the run fails:

```bash
source <miniconda>/etc/profile.d/conda.sh && conda activate sable
export PATH="$HOME/.cargo/bin:$PATH"
cd <sable>
```

plus datasets generated (`sable-generate-datasets`) and circuits present
(`sable-generate-circuits`; generated, not committed).

## The two steps

```bash
# 1. build + run -> results/sable-<config>-<pattern>.log, and .dot profiles
make run config=pisces-l2l3-acl update_pattern=security

# 2. parse the .dot profiles -> results/timing-<config>-<pattern>.log
make sable-timing-profile config=pisces-l2l3-acl update_pattern=security
```

Step 2 requires step 1 to have completed — it reads the `.dot` files step 1 wrote
under `timing-profiles/<config>/<pattern>/`.

Both parameters are mandatory; the binary is `<config>-<pattern>`. Patterns with
a `.` in them get it replaced by `-` for the cargo target (`$(subst .,-,...)`).

### Sweeps

```bash
make run-all-sable-experiments        # all configs x patterns, run + timing profile
make sable-timing-profiles-all-configs
```

`run-all-sable-experiments` does **not** cover the ovn `benchmark_skipped_tables_*`
patterns — run those by hand. Neither sweep stops on failure, so check the logs
rather than the exit code.

**Always build `--release`.** `make run-debug` is ~10x slower and is for
correctness checking only; never quote timings from a debug build.

## What a run does

One circuit per pipeline, stepped three times:

1. **base step** — load base ruleset + traffic, `circuit.step()`, populating the
   megaflow cache. Logs `Number of megaflows in the output`.
2. **insert step** — feed update rules with weight `INSERT` (+1), step.
3. **delete step** — feed the same rules with weight `DELETE` (-1), step.

Each step dumps a timing profile, written by Feldera's DBSP, into `timing-profiles/<config>/<pattern>/sable_{init,insert,delete}/<hash>/0.dot`.

"Early eviction" callbacks fire when the update table's output changes, which is
the mechanism Sable uses to evict affected megaflows before the full pipeline
finishes — hence two TTU figures below.

## Reading the numbers

`get_sable_timing.py` sums per-table node times out of the `.dot` graphs and
differences them:

```
Time-to-Update (TTU) for insertions: 127.37 ms      (insert_total - init_total)
Time-to-Update (TTU) for deletions:  151.27 ms      (delete_total - insert_total)
Average Time-to-Update (TTU):        139.32 ms
Callback table: T4
TTU for insertions with early evictions: 23.67 ms   (same, but callback table only)
TTU for deletions  with early evictions: 25.58 ms
Average ... with early evictions:        24.62 ms
```

**TTU is the headline metric.** The "early evictions" variant is the one that
shows Sable's advantage — it is the delay before the affected megaflows can be
evicted, rather than the whole-circuit settle time.

The callback table is auto-derived as the highest-numbered table receiving
updates, not configured.

## What varies between runs

- **TTU timings** depend on the hardware and on machine load. Compare them only
  within one machine, and only from release builds.
- **Megaflow counts** depend only on the datasets, which are deterministic (see
  `sable-generate-datasets`). Keep `params.seed` unchanged to regenerate the same
  datasets.
- Leftover directories in `rulesets/updates/<pipe>/` from removed patterns are
  ignored: only patterns listed in the YAML are processed.

## Costs

| | |
|---|---|
| cold full build (60 bins) | ~90 s |
| pisces run | ~15 s |
| ovn run (30 tables) | ~1–2 min |
| timing profile per run | ~30–60 s |
| full sweep | hours |

## Other targets

```bash
make show-pipeline config=pisces-l2l3-acl      # DAG -> pipeline-dots/<name>.pdf
make sable-timing-profile-to-pdf config=... update_pattern=...
make clean-results                             # rm results/*.log
make clean-timing-profiles
make format                                    # cargo +nightly fmt
```

`sable-timing-profile-to-pdf` runs `make -C` inside each profile directory and
expects a Makefile emitted by Feldera's DBSP plus a LaTeX chain — it is the least-exercised
target here.

There is **no plotting code in this repo**; the logs are text. Plotting code
lives in the companion [ggplots](https://github.com/Sable-Incremental-Cache-Eviction/ggplots) repository.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `no bin target named ...` | pattern not generated — `sable-generate-circuits` |
| `Failed to open .../t<N>_wc<M>.csv` | datasets missing — `sable-generate-datasets` |
| `IndexError` in `get_sable_timing.py` | no `.dot` profiles — `make run` first |
| `ModuleNotFoundError: pydot` | conda env not active |
| Timings look ~10x slow | debug build; use `make run` not `make run-debug` |

## Related

`sable-generate-datasets`, `sable-generate-circuits`, `sable-env-bootstrap`.
