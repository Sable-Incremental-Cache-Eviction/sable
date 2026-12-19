---
name: sable-generate-datasets
description: Generate the update/base rulesets, per-table CSVs and traffic traces that Sable binaries read at runtime. Use when rulesets/generated or rulesets/updates is empty, when a run fails to open a CSV, or before running any experiment on a fresh checkout. Also documents how seeding makes the datasets deterministic.
---

# Sable: generating datasets

`rulesets/` is a git submodule (the rulesets repository). Check it out first
(`git submodule update --init`); its `configs/` and `gigaflow/` hold every
input below.

`rulesets/updates/` and `rulesets/generated/` are **empty on a fresh checkout**;
the submodule's `.gitignore` excludes their contents. The binaries read from
`rulesets/generated/`, so nothing runs until these are built. The raw inputs
they derive from are in `rulesets/gigaflow/` (63 MB).

Requires the `sable` conda env — see `sable-python-env`.

## The two steps, in order

```bash
source <miniconda>/etc/profile.d/conda.sh && conda activate sable

# 1. split each pipeline's ruleset into base + update rules, per update pattern
make generate-pipebench-updates-for-sable config=pisces-l2l3-acl

# 2. convert those into per-table/per-wildcard CSVs + a traffic trace
make generate-pipebench-pipeline-for-sable config=pisces-l2l3-acl
```

Step 2 is a convenience alias for `generate-pipebench-rulesets-for-sable` +
`generate-pipebench-traffic-for-sable`.

**Step 1 must come first.** Step 2 processes the config's update patterns whose
directories step 1 created; with no updates present it silently produces nothing.

### All five configs

```bash
make generate-pipebench-updates-and-pipeline-for-sable-all-configs
```

Takes a few minutes and produces ~600 MB. Note this target ignores failures in
individual configs (no `set -e`), so check the output rather than the exit code.

## What comes out

```
rulesets/
├── updates/<pipe>/<pattern>/               # ~83 MB total
│   └── {base,add,delete}_ruleset.ovs
└── generated/<pipe>/<pattern>/             # ~515 MB total
    ├── traffic.csv                         # 100k packets (50k for cache_size_50K)
    ├── base_ruleset/
    │   └── {t<N>_wc<M>.csv, per_table_wcs.csv}
    └── add_ruleset/
        └── {t<N>_wc<M>.csv, per_table_wcs.csv}
```

`per_table_wcs.csv` (`table,wildcard,rules,fields`) is the pivotal artifact: it
is both what the Rust binary loads and what the **code generator reads to decide
the circuit's shape**. See `sable-generate-circuits`.

A "wildcard" (`wc`) is a distinct combination of matched fields within one table
— e.g. pisces table 5 has 7 of them, from `nw_src-nw_dst-nw_proto-tp_src-tp_dst`
down to bare `priority`. Each becomes its own input handle in the circuit.

## Config → paths

| config | tables | patterns | generated under |
|---|---|---|---|
| `pisces-l2l3-acl` | 7 | 11 | `rulesets/generated/pisces/l2l3-acl` |
| `cord-ofdpa` | 10 | 11 | `rulesets/generated/cord/ofdpa` |
| `openflow-ttp-l2l3-acl` | 8 | 11 | `rulesets/generated/openflow-ttp/l2l3-acl` |
| `antrea-ovs` | 22 | 11 | `rulesets/generated/antrea/ovs` |
| `ovn-logical-switch` | 30 | 16 | `rulesets/generated/ovn/logical-switch` |

60 `(config, pattern)` datasets in total. All configs read the **low-locality**
Gigaflow rulesets in `rulesets/gigaflow/low-locality/`.

## Verify completeness

```bash
python - <<'EOF'
import yaml, os
ok = miss = 0
for f in sorted(os.listdir('rulesets/configs')):
    c = yaml.safe_load(open('rulesets/configs/' + f)); b = c['params']['build']
    for p in c['update_patterns']:
        d = os.path.join(b['rules']['path'], p)
        need = [os.path.join(d, 'traffic.csv'),
                os.path.join(d, b['base_ruleset_name'], 'per_table_wcs.csv'),
                os.path.join(d, b['add_ruleset_name'], 'per_table_wcs.csv')]
        bad = [x for x in need if not os.path.exists(x)]
        (print(f"MISSING {c['name']}/{p}: {bad}"), miss := miss + 1) if bad else (ok := ok + 1)
print(f"complete: {ok}  incomplete: {miss}")   # expect 60 / 0
EOF
```

## Determinism

Each generator calls `random.seed(params.seed)` once and processes the config's
`update_patterns` in YAML order, so every pattern draws its own slice of one
random stream:

- `pipebench_to_sable_updates.py`: which rules become update rules
- `pipebench_to_sable_rules.py`: rule IDs
- `pipebench_to_sable_traffic.py`: packet IDs (`traffic.csv` column 0)

Regenerating with the same configs gives byte-identical datasets on any machine.
Reordering, adding, removing or resizing a pattern changes the data of every
pattern after it in the YAML, so treat the pattern list as part of the
experiment definition.

Packet IDs affect results, not just bookkeeping: packets are ZSet-keyed on the
full struct including `id`, so different IDs change duplicate-packet collapsing
and move megaflow counts slightly. TTU timings do not depend on them.

## Troubleshooting

| Symptom | Fix |
|---|---|
| Step 2 produces nothing | step 1 not run for that config |
| `FileNotFoundError` on `clean_ruleset.ovs` | `params.openflow_ruleset.path` in the config is wrong; it is relative to the repository root |
| `ValueError: Sample larger than population` | `update_patterns.<p>.size` exceeds eligible rules in that table (the ovn `skipped_tables` comments record this) |
| Want to regenerate clean | `make clean-generated-rulesets`, then both steps again |

## Related

`sable-python-env`, `sable-generate-circuits`, `sable-run-experiments`.
