---
name: sable-python-env
description: Create and use the "sable" conda environment that every Python tool in the repo depends on. Use when a make target fails with ModuleNotFoundError for box/pydot/yaspin, when `dot` is missing, or when setting up conda from scratch including the Anaconda ToS blocker.
---

# Sable: Python environment

Every `make` target except `build`/`run` shells out to Python. None of them work
without this environment activated.

## Activate (do this before any make target)

```bash
source <miniconda>/etc/profile.d/conda.sh
conda activate sable
export PATH="$HOME/.cargo/bin:$PATH"
```

Both lines matter: `make run` invokes cargo, and several targets chain Python and
cargo in one recipe. Put both in any script you write.

## Create from the committed spec

```bash
conda env create -f environment.yml    # env name "sable" comes from the file
```

`environment.yml` lists `nodefaults`, but some conda versions still add the
Anaconda `defaults` channels configured by Miniconda or Anaconda. With Miniforge
there are none, and the command above just works.

## Create by hand (Miniconda or Anaconda without accepted terms)

`conda create` and `conda install` accept `--override-channels`, which keeps
`defaults` out (`conda env create` does not):

```bash
conda create -y -n sable --override-channels -c conda-forge python=3.10
conda install -y -n sable --override-channels -c conda-forge \
  pyyaml python-box jinja2 pydot yaspin graphviz
```

### Why keep `defaults` out

Conda ≥ 25 refuses to install from the Anaconda `defaults` channels until their
commercial Terms of Service are accepted:

```
CondaToSNonInteractiveError: Terms of Service have not been accepted for the
following channels: https://repo.anaconda.com/pkgs/main ...
```

**Do not run `conda tos accept` on the user's behalf** — that is accepting a
commercial license agreement for them. conda-forge carries every package Sable
needs, so pinning to it sidesteps the question entirely. If a user explicitly
asks to accept the ToS, that is their call to make.

## Installing conda itself

If there is no conda on the machine, install Miniforge, which uses conda-forge
only and has no Terms-of-Service gate. Ask where it should go rather than
assuming; a user may already have a conda installation they do not want
polluted.

```bash
curl -fsSL -o /tmp/miniforge.sh \
  "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-$(uname)-$(uname -m).sh"
bash /tmp/miniforge.sh -b -p <miniconda>
```

`-b` is batch mode (no prompts, no shell rc modification), `-p` is the install
prefix (`$HOME/miniforge3` in the README).

## What each package is for

| Package | Used by |
|---|---|
| `pyyaml` | `utils.parse_yml_config` — reads `rulesets/configs/*.yml` |
| `python-box` | `utils.parse_yml_config` — wraps config in attribute-access `Box` |
| `jinja2` | `sable-generator/` — renders `templates/*.j2` into Rust |
| `pydot` | `get_sable_timing.py` — parses the `.dot` profile graphs from Feldera's DBSP |
| `yaspin` | `get_sable_timing.py` — progress spinner |
| `graphviz` | supplies the `dot` **binary** for `make show-pipeline` |

`graphviz` and `pydot` are separate needs: pydot parses `.dot` files (no binary
required), `show_pipeline.py` shells out to `dot` to render a PDF.

## Verify

```bash
python -c "import yaml, box, jinja2, pydot, yaspin; print('py deps ok')"
dot -V
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'box'` | env not activated, or you used the system python. The package is `python-box`; the import is `box` |
| `CondaToSNonInteractiveError` | add `--override-channels -c conda-forge` |
| `make show-pipeline` → `FileNotFoundError: 'dot'` | `conda install -n sable -c conda-forge graphviz` |
| `python -m rule-generator...` looks invalid (hyphen in module name) | it is fine — runpy tolerates it; this is how the Makefile calls it |

## Related

`sable-env-bootstrap`, `sable-generate-datasets`.
