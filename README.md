# CrabForge

Rust project template, reusable GitHub Actions workflows, and Renovate preset for Rust Edition 2024 CLIs and libraries.

CrabForge separates boilerplate into three update layers so downstream repositories stay minimal and drift-free:

- **Referenced (zero drift):** [`.github/workflows/rust-ci.yml`](.github/workflows/rust-ci.yml), [`.github/workflows/rust-release.yml`](.github/workflows/rust-release.yml), and [`default.json`](default.json) (Renovate preset). Downstream repos hold ~15-line callers and a 4-line Renovate config.
- **Synced via Copier 3-way merge:** Strict `[workspace.lints]` and `[profile.release]` in `Cargo.toml`, `clippy.toml`, `tests/architecture_conformance.rs`, `AGENTS.md`, `.gitignore`, and optional PyO3/maturin wheel packaging (`crates/<name>-py`, `pyproject.toml`, `tests/wheel`).
- **Scaffolded once (`_skip_if_exists`):** `src/architecture.rs` (compile-time acyclic component DAG), `src/lib.rs`, `src/cli.rs` or `src/core.rs`, `src/bin/<name>.rs`, and `README.md`.

## Day-0: Create a New Rust Project

```bash
jj git init --colocate my-project
cd my-project
uvx --from 'copier>=9.4,<10' copier copy gh:Kajiih/CrabForge .
cargo generate-lockfile
```

Every generated repository includes:

- **Edition 2024 + Resolver 3** with strict `[workspace.lints]` (`clippy::pedantic`, `nursery`, `cargo`, `unwrap_used`/`expect_used`/`panic` denied outside tests, `missing_docs`, `unsafe_code = "deny"`).
- **Mandatory compile-time Architecture DAG** (`src/architecture.rs` + `tests/architecture_conformance.rs`) verifying topological acyclicity, top-level module parity, narrowed public surface, and (for Python wheels) `crates/<name>-py` isolation.
- **Optional `cp310-abi3` Python wheel packaging** (enabled by default for CLIs, skipped for libraries) with `maturin`, Apple Silicon Mach-O `LC_CODE_SIGNATURE` preservation, and `pytest tests/wheel` verification.
- **`zizmor`-audited CI & Release callers** targeting 5-platform standalone binaries (`x86_64`/`aarch64` static `musl`, `aarch64`/`x86_64` macOS, Windows MSVC), optional PyO3 wheels, and optional OIDC trusted publishing to PyPI and crates.io.

## Day-2: Update an Existing Project

In a colocated `jj` repository (Copier requires a clean Git working tree):

```bash
jj new -m "chore: update project template"
jj git export
uvx --from 'copier>=9.4,<10' copier update --defaults --skip-answered
jj status
```

With the Renovate GitHub App enabled on your repositories, Renovate also watches `.copier-answers.yml` via [`default.json`](default.json) and opens automated PRs whenever a new CrabForge SemVer tag is published, alongside grouped GitHub Actions SHA-pin and Cargo dependency PRs. Renovate leaves the rendered `ci.yml` and `release.yml` alone, because template updates own them; put repository-specific CI jobs in separate workflow files.

## Verifying CrabForge Locally

```bash
python3 scripts/verify_template.py --with-wheel
```

This renders all three canonical variants (`cli-wheel`, `cli-only`, `library`), checks `cargo fmt`, `cargo clippy`, `cargo test`, public and private `cargo doc`, `omnicoach code`, `maturin` wheel/sdist verification, and a full `v0.1.0 -> v0.2.0` `copier update` cycle.

## Roadmap

Tracked incremental improvements deferred from v0.1:

- [ ] Adopt CrabForge retroactively into `Kajiih/adfontes` and `Kajiih/omnicoach` (switching their CI/release workflows to CrabForge reusable workflows).
- [ ] Add optional `cargo-deny` (`deny.toml`) and `cargo-nextest` support in `rust-ci.yml` when repositories need advisory/license enforcement or faster test matrices.
- [ ] Prototype composable Copier overlays (separate `.copier-answers.<overlay>.yml` files) for optional stdio MCP server scaffolding and collocated agent `SKILL.md` bundles once ≥2 repos share the pattern.
- [ ] Evaluate extracting `define_architecture!` and conformance helpers into a tiny shared crate if the macro evolves frequently across ≥5 active repositories.

## License

MIT. See [LICENSE](LICENSE).
