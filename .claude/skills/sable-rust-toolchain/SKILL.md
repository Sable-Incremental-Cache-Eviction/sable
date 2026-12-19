---
name: sable-rust-toolchain
description: Install and pin the Rust toolchain for building Sable. Use when cargo/rustup is missing, when a build fails with "edition 2024", "lock file version 4", or "no such command fmt", or when deciding which Rust version Sable needs. Covers why Rust 1.70 cannot build Sable.
---

# Sable: Rust toolchain

## The version rule (read this first)

**Sable needs Rust 1.83.0. Rust 1.70 cannot build it.** This is not a
preference — Feldera's DBSP 0.47 hard-fails on 1.70 in two independent ways. If someone
asks for 1.70, install it as the global default if they want, but the repo must
still build on 1.83 via `rust-toolchain.toml`. Do not silently "fix" this by
downgrading dependencies; it will not work.

Three toolchains are in play:

| Toolchain | Role | Required? |
|---|---|---|
| `1.83.0` | builds Sable + Feldera's DBSP | **yes** |
| `nightly` | `cargo +nightly fmt`, invoked by the code generator's `--format` | yes, if generating circuit code |
| whatever the user set as `rustup default` | unrelated to Sable | no |

## Install

```bash
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs -o /tmp/rustup-init.sh
sh /tmp/rustup-init.sh -y --profile default --no-modify-path
export PATH="$HOME/.cargo/bin:$PATH"

rustup toolchain install 1.83.0 --profile minimal
rustup toolchain install nightly --profile minimal --component rustfmt
```

`--no-modify-path` keeps rustup out of the user's shell rc. Every Sable command
then needs `export PATH="$HOME/.cargo/bin:$PATH"` first — include it in any
script you write.

To set a specific global default (e.g. the user insists on 1.70 for other
projects): `rustup toolchain install 1.70.0 --profile default && rustup default 1.70.0`.
This does not affect Sable, because of the pin below.

## The pin

`rust-toolchain.toml` at the repo root scopes 1.83 to this repo only:

```toml
[toolchain]
channel = "1.83.0"
```

Verify the pin is doing its job — this is the check that matters:

```bash
cd <sable> && cargo --version   # -> 1.83.0
cd ~                       && cargo --version   # -> whatever the global default is
```

An explicit `cargo +nightly fmt` still overrides the pin, which is why the code
generator works.

## Why 1.70 fails

Both failures are in the dependency graph of Feldera's DBSP, not in Sable's own code.

1. **Lockfile v4.** Sable's committed `Cargo.lock` (derived from the lockfile of Feldera's DBSP — see
   `sable-dbsp-dependency`) is format v4, understood only by cargo ≥ 1.78:

   ```
   error: failed to parse lock file at: .../Cargo.lock
   Caused by: lock file version `4` was found, but this version of Cargo does
   not understand this lock file
   ```

2. **Edition 2024 transitive deps.** Resolving from scratch on 1.70 pulls
   `icu_locale_core` (via `idna` → `url`) and siblings, which are edition 2024:

   ```
   error: failed to download replaced source registry `crates-io`
   Caused by: failed to parse the `edition` key
   Caused by: this version of Cargo is older than the `2024` edition, and only
   supports `2015`, `2018`, and `2021` editions.
   ```

Feldera's CI for DBSP pins 1.83.0 (`.github/workflows/ci-pre-mergequeue.yml`), which
is where the 1.83 choice comes from. On 1.83 the full build is clean in ~90s.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `cargo: command not found` | rustup not on PATH | `export PATH="$HOME/.cargo/bin:$PATH"` |
| `lock file version 4 ... not understand` | cargo < 1.78 | ensure `rust-toolchain.toml` exists and you are inside the repo |
| `older than the 2024 edition` | resolving fresh on old cargo | same; do **not** delete `Cargo.lock` to "fix" it |
| `no such command: fmt` on `+nightly` | nightly installed without rustfmt | `rustup component add rustfmt --toolchain nightly` |
| `error: toolchain '1.83.0' is not installed` | pin present, toolchain absent | `rustup toolchain install 1.83.0 --profile minimal` |

## Related

`sable-dbsp-dependency` (lockfile seeding), `sable-env-bootstrap` (full setup order).
