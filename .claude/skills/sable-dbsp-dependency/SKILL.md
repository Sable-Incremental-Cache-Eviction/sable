---
name: sable-dbsp-dependency
description: How Sable depends on Feldera's DBSP (a pinned git dependency on github.com/feldera/feldera) and the committed Cargo.lock that keeps the build resolvable. Use when the build cannot fetch or find the dbsp crate, when dependency resolution pulls edition-2024 crates, or when moving to another revision of Feldera's DBSP.
---

# Sable: depending on Feldera's DBSP

Sable depends on Feldera's DBSP as a **git dependency on [feldera/feldera](https://github.com/feldera/feldera)**, pinned to the
commit of the `v0.47.0` release:

```toml
dbsp = { git = "https://github.com/feldera/feldera", rev = "20d4ba570b29d44d0f0d8bb2ec2df16f9640545b" } # v0.47.0
```

Nothing has to be cloned by hand. On the first build cargo fetches the Feldera
repository (about 210 MB) into `~/.cargo/git/`, checks out that commit, and
builds the `dbsp` crate plus the workspace crates it needs (`feldera-types`,
`feldera-storage`, `feldera-ir`). Later builds reuse the cache. Feldera's DBSP 0.47.0 is
not published on crates.io, which is why it is a git dependency.

Pin a full commit hash, not the tag: a tag can be moved, a commit cannot.

## The committed `Cargo.lock` — do not delete it

`Cargo.lock` is committed. It is derived from the lockfile of Feldera's DBSP, which pins a
dependency set that upstream CI tests. Without it, cargo resolves every
transitive dependency to its newest version, which pulls edition-2024 crates and
breaks the build on Rust 1.83.

The lockfile is format v4, so it needs cargo ≥ 1.78 — see `sable-rust-toolchain`.

**If a build ever fails with an edition-2024 error, check whether `Cargo.lock`
was deleted or regenerated.** Deleting it is never the fix; restore it from git.

## Verify

```bash
cd <sable>
export PATH="$HOME/.cargo/bin:$PATH"
cargo build --release --locked      # --locked fails if Cargo.lock would need changes
```

A cold build compiles roughly 440 crates including actix, hyper, reqwest and
tokio — Feldera's DBSP pulls in a large dependency graph even though Sable uses
only its circuit API. This is expected, not a misconfiguration.

## Moving to another revision of Feldera's DBSP

1. Change `rev` in `Cargo.toml` to the new full commit hash.
2. Run `cargo update -p dbsp` to move the four Feldera crates in `Cargo.lock` to
   that commit. If the new revision needs newer versions of other crates, seed
   the lockfile from that revision's `Cargo.lock` in the Feldera repository
   instead of letting cargo pick the newest versions.
3. Build with `--locked`, regenerate the circuits, and expect API drift in the
   generator templates (`sable-generator/templates/`).

## Troubleshooting

| Symptom | Fix |
|---|---|
| `failed to fetch` / `failed to load source for dependency 'dbsp'` | no network access to github.com on the first build; cargo needs it once to fill `~/.cargo/git/` |
| `edition 2024` errors | `Cargo.lock` deleted or regenerated — restore it with `git checkout Cargo.lock` |
| `lock file version 4 ... not understand` | cargo too old; see `sable-rust-toolchain` |
| `the lock file needs to be updated but --locked was passed` | `Cargo.toml` and `Cargo.lock` disagree, usually after editing `rev`; see "Moving to another revision of Feldera's DBSP" |

## Related

`sable-rust-toolchain`, `sable-env-bootstrap`.
