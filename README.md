# env-optimizer

**Find out where your disk went after years of Python, Node, Go, Rust, Java, .NET, Ruby, PHP and mobile work, and take it back safely.**

[![PyPI](https://img.shields.io/pypi/v/env-optimizer)](https://pypi.org/project/env-optimizer/)
[![CI](https://github.com/bugraskl/env-optimizer/actions/workflows/ci.yml/badge.svg)](https://github.com/bugraskl/env-optimizer/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab)
![No dependencies](https://img.shields.io/badge/dependencies-none-2b3fbf)
![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey)

A developer machine piles up toolchains: three Pythons from uv, one from conda, one from an old installer; Node from nvm and from the official installer; Go SDKs, Rust nightlies, .NET SDKs. Every one of them has a package cache. Move a cache with `UV_CACHE_DIR` or `npm config set cache` and the old one stays on disk forever. Abandoned projects keep gigabytes of `node_modules`, `.venv` and `target/`.

`envopt` finds all of that, draws it as a map, and removes what you pick, using each tool's own uninstall or clean command where one exists.

![envopt panel: survey, select the leftovers and idle projects, clear them with live progress](docs/demo.gif)
<sub>Recorded with synthetic demo data (`python tools/demo_server.py`); nothing real was deleted.</sub>

## Install

Needs Python 3.10 or newer. No other dependencies.

```sh
uv tool install env-optimizer
# or
pipx install env-optimizer
# or run it once without installing
uvx --from env-optimizer envopt ui
```

## Use

```sh
envopt ui                 # open the interactive disk map in your browser
envopt scan               # the same survey as a terminal report
envopt clean --orphans    # preview what would be removed; add --yes to do it
```

By default project folders are searched under your home directory. Point it elsewhere with `--roots D:\code E:\work`, or skip the project search with `--roots` and nothing after it. A full survey of a busy machine takes a minute or two, most of it measuring folder sizes.

### The panel

`envopt ui` starts a small server on `127.0.0.1` and opens your browser.

- **The map** shows every runtime, cache and dependency folder as a parcel sized by bytes, grouped by language. Hatched parcels can go.
- **The summary** totals each kind of reclaimable space, with one click to select a whole kind.
- **The land register** lists every parcel with its status, size, idle time and location. Things you have to remove by hand (an overlapping runtime, a conda environment) show the command, ready to copy.
- **Clear** asks once, inline, then shows live progress: which item it is on, bytes deleted so far, elapsed time, and a warning if a folder stops making progress (usually a file another program holds open). Each parcel turns cleared on the map as soon as it is done, and the space actually freed is measured on disk at the end.

### Cleaning from the terminal

`envopt clean` is always a dry run unless you add `--yes`.

| Flag | Removes | How |
|------|---------|-----|
| `--orphans` | caches at a location the tool no longer uses (e.g. `%LOCALAPPDATA%\uv\cache` after you set `UV_CACHE_DIR`), and `Lib`/`Scripts` left behind by uninstalled Pythons | delete the folder |
| `--runtimes` | an older patch when the same manager has a newer one in that series (uv 3.13.11 next to 3.13.13), or the same version installed twice | the manager's own uninstall: `uv python uninstall`, `nvm`/`fnm`/`pyenv uninstall`, `mise`/`asdf uninstall`, `scoop cleanup` |
| `--stale` | `node_modules`, Python venvs and Rust `target/` of projects untouched for `--stale-days` (default 90) | delete the folder |
| `--caches` | active package caches; tools download again when needed | the tool's command (`uv cache clean`, `npm cache clean --force`, `go clean -modcache`, `conda clean --all`, `pnpm store prune`, ...) or delete |

## What it knows about

| | Runtimes and SDKs | Caches |
|---|---|---|
| Python | uv, pyenv, conda, python.org installers, mise, asdf, scoop, anything on `PATH` | uv, pip, poetry, conda packages, Hugging Face and PyTorch model downloads |
| JavaScript | nvm, nvm-windows, fnm, volta, mise, asdf, scoop, installers | npm, yarn (classic and berry), pnpm, bun, deno, node-gyp headers, Playwright, Puppeteer, Cypress and Electron downloads |
| Go | `PATH`, `golang.org/dl` SDKs, mise, asdf, scoop | module cache, build cache |
| Rust | rustup toolchains | cargo registry and git checkouts, rustup downloads |
| .NET / JVM | .NET SDKs, JDKs (IntelliJ downloads, sdkman, Temurin, Zulu, Corretto, Microsoft, Oracle...) | NuGet, Maven, Gradle caches and wrapper distributions, Coursier, Ivy |
| Ruby | rbenv, rvm, mise, asdf | Bundler |
| PHP | | Composer |
| Mobile | Flutter SDKs managed by FVM (`~/fvm/versions` or `FVM_CACHE_PATH`), Android NDKs, build-tools and emulator images | Dart/Flutter pub, CocoaPods, Xcode DerivedData |
| Game dev | | Unity package and asset downloads |

Project folders: `node_modules`, any Python venv (`pyvenv.cfg`), and `target/` next to a `Cargo.toml`.

Not covered yet: Docker images and volumes (use `docker system df` / `docker system prune`), IDE caches, and system package managers. Pull requests for more tools are welcome.

## How is this different?

| Tool | What it does | What envopt adds |
|---|---|---|
| `uv cache prune`, `npm cache clean`, `go clean`... | cleans one tool's current cache | finds every tool's cache at once, plus the **old** cache folders a tool stopped using after you moved it |
| npkill, kondo | delete `node_modules` / build folders per project | also runtimes, SDKs and global caches, and links venvs to the interpreters they need |
| ncdu, dua, WizTree | show what is big on a disk | knows what each folder **is** (a second copy of Python 3.12, an orphaned npm cache) and how to remove it properly |

It only reads until you choose something, and every removal goes through the tool's own uninstall or clean command when one exists.

## Safety

- **It asks each tool where its cache lives now** (`uv cache dir`, `npm config get cache`, `go env GOCACHE`, ...) before calling anything a leftover.
- **It never auto-removes an interpreter a venv still uses.** Every venv found, plus uv, pipx and poetry tool venvs, is linked to its base interpreter through `pyvenv.cfg`. A venv outside the scanned folders can't be seen, so scan the folders where you keep projects.
- **Overlapping runtimes and conda environments are only reported.** Which Python 3.12 you keep, conda's or uv's, is your call; the command to remove one is shown.
- **OS-managed installs** (`/usr`, Homebrew, Xcode) are never touched.
- **The panel only listens on 127.0.0.1**, rejects requests without the per-session key from the printed link, rejects foreign `Host` headers, and only removes items from its own last scan.
- Deleting is permanent. Nothing goes to the trash.
- Links and junctions inside a folder are removed as links; what they point to is never touched.

## Good to know

- Sizes count hard-linked files in full. uv, conda and pnpm hard-link packages into environments, so cleaning their caches can free less than the size shown. The amount reported after cleaning is measured from the disk.
- A project's idle time comes from its newest top-level file or `.git/index`, not from a full walk.
- Under WSL, Windows tools visible on `PATH` are ignored so Linux caches aren't mistaken for leftovers.

## Development

```sh
python -m pytest                # tests
python tools/demo_server.py     # the panel with synthetic data at http://127.0.0.1:8765/#t=demo
```

The panel is a single file, `envopt/ui.html`, with no build step. Issues and pull requests are welcome, especially for tools and install locations it doesn't know yet.

## License

MIT
