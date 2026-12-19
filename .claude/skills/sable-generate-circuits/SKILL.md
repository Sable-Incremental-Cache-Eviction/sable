---
name: sable-generate-circuits
description: Generate the Rust circuit, built on Feldera's DBSP, and the binary entry point for a (config, update_pattern) pair from the Jinja2 templates. Use when src/circuits or src/bin is empty, after editing a pipeline YAML or a template, or when a binary name does not exist for a pattern you want to run.
---

# Sable: generating circuit code

Every `(config, update_pattern)` pair gets its **own** Rust circuit and its own
binary — 60 of each in total. They are generated and gitignored (`src/bin/`,
`src/circuits/`), so a fresh checkout must run this before `cargo build`.

Rerun it when you change a pipeline YAML, change a `templates/*.j2`, or find a
pattern with no binary.

## Prerequisites

1. `sable` conda env activated (`sable-python-env`).
2. **Datasets already generated** for that pair — the generator reads
   `rulesets/generated/<pipe>/<pattern>/{base,add}_ruleset/per_table_wcs.csv`
   to decide how many input handles the circuit needs. See
   `sable-generate-datasets`. This is a real ordering constraint: code
   generation depends on data generation, not the other way round.
3. `nightly` toolchain, because `--format` shells out to `cargo +nightly fmt`.

## Commands

```bash
# one pair
make sable-generate-code config=pisces-l2l3-acl update_pattern=security

# every pattern in one config
make sable-generate-code-full-configuration config=pisces-l2l3-acl

# all 5 configs x all their patterns (60)
make sable-generate-code-all-configs

make clean-sable-code      # wipes src/circuits/* and src/bin/*
```

## What it writes

| Path | Case | Note |
|---|---|---|
| `src/circuits/<config>_<pattern>.rs` | snake_case | exports `build_<name>_circuit()` |
| `src/bin/<config>-<pattern>.rs` | kebab-case | the binary; name = cargo `--bin` target |

The naming split is not cosmetic: `build.rs` scans `src/circuits/` and emits
`pub mod` declarations into `OUT_DIR`, so circuit filenames must be valid Rust
identifiers; cargo derives `--bin` names from `src/bin/` filenames, which the
Makefile spells with hyphens.

Nothing needs to be registered by hand — no `lib.rs` edit, no `[[bin]]` section
in `Cargo.toml`. `build.rs` handles the first, cargo auto-discovery the second.

## Generator layout

```
sable/
├── sable-generator/
│   ├── sable_gen.py                # Entry point for one (config, pattern)
│   ├── sable_gen_all.py            # Loops every pattern in a config
│   ├── sable_circuit_gen.py        # Builds the circuit fn
│   ├── sable_main_gen.py           # Builds main()
│   └── templates/*.j2              # Jinja2 sources
└── utils.py                        # parse_yml_config + get_circuit_configuration
```

`utils.get_circuit_configuration` merges the base and add rulesets' wildcard
tables and **asserts they agree** where both define the same `(table, wc)`. An
`AssertionError` here means the two rulesets disagree on a wildcard's field set —
regenerate datasets rather than editing the generator.

## Verify

Generation is deterministic: the same datasets and templates always produce
byte-identical files.

```bash
cp -a src /tmp/src-before
make sable-generate-code-all-configs
diff -r /tmp/src-before src
# expect: no output
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `FileNotFoundError: .../per_table_wcs.csv` | datasets not generated for that pair |
| `subprocess ... 'cargo' ... returned non-zero` on `--format` | nightly or rustfmt missing: `rustup toolchain install nightly --component rustfmt` |
| `AssertionError: Table N, WC M: [...] != [...]` | base/add rulesets disagree; regenerate datasets |
| New pattern added to YAML but `cargo run` says no such bin | run `sable-generate-code` for it, then rebuild |
| `TemplateNotFound` | `params.jinja_templates_path` is relative to CWD — run from the repo root |

## Related

`sable-generate-datasets` (must run first), `sable-run-experiments`, `sable-rust-toolchain`.
