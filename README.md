# CrabForge

Rust project template, reusable GitHub Actions workflows, and Renovate preset for Rust Edition 2024 CLIs and libraries.

CrabForge separates boilerplate into three update layers so downstream repositories stay minimal and drift-free:

- **Referenced (zero drift):** [`.github/workflows/rust-ci.yml`](.github/workflows/rust-ci.yml), [`.github/workflows/rust-release-artifacts.yml`](.github/workflows/rust-release-artifacts.yml), and [`default.json`](default.json) (Renovate preset). Both reusable workflows only build, test, and upload artifacts. Downstream repos hold a thin `ci.yml` caller, a `release.yml` that calls the artifact build and runs the publishing jobs, and a minimal Renovate config.
- **Synced via Copier 3-way merge:** Strict `[workspace.lints]` and `[profile.release]` in `Cargo.toml`, `clippy.toml`, `rustfmt.toml`, `deny.toml`, `tests/architecture_conformance.rs`, `AGENTS.md`, `.gitignore`, and optional PyO3/maturin wheel packaging (`crates/<name>-py`, `pyproject.toml`, `tests/wheel`).
- **Scaffolded once (`_skip_if_exists`):** `src/architecture.rs` (compile-time acyclic component DAG), `src/lib.rs`, `src/cli.rs` or `src/core.rs`, `src/bin/<name>.rs`, and `README.md`.

## Day-0: Create a New Rust Project

```bash
jj git init --colocate my-project
cd my-project
uvx --from 'copier>=9.4,<10' copier copy https://github.com/Kajiih/CrabForge .
cargo generate-lockfile
```

Every generated repository includes:

- **Edition 2024 + Resolver 3** with strict `[workspace.lints]` (`clippy::pedantic`, `nursery`, `cargo`, `unwrap_used`/`expect_used`/`panic` denied outside tests, `missing_docs`, `unsafe_code = "deny"`).
- **Mandatory compile-time Architecture DAG** (`src/architecture.rs` + `tests/architecture_conformance.rs`) verifying topological acyclicity, top-level module parity, narrowed public surface, and (for Python wheels) `crates/<name>-py` isolation.
- **Optional `cp310-abi3` Python wheel packaging** (enabled by default for CLIs, skipped for libraries) with `maturin`, Apple Silicon Mach-O `LC_CODE_SIGNATURE` preservation, and `pytest tests/wheel` verification across Python `3.10` and `3.14`.
- **`zizmor`-audited CI & Release callers** with `cargo-deny` dependency auditing (`deny.toml`), targeting 3-platform standalone binaries (`x86_64`/`aarch64` static `musl` and Apple Silicon `aarch64` macOS), optional PyO3 wheels (Linux `x86_64`/`aarch64` `manylinux_2_28` and Apple Silicon macOS), SLSA v1.0 release artifact attestations on public CLI repositories (`gh attestation verify <artifact> --repo <owner>/<repo>`), and optional OIDC trusted publishing to PyPI and crates.io.

### Publishing Setup

The generated `.github/workflows/release.yml` runs the publishing jobs (GitHub Release, PyPI, crates.io) itself rather than in a reusable workflow: [PyPI trusted publishing rejects reusable workflows](https://docs.pypi.org/trusted-publishers/troubleshooting/#reusable-workflows-on-github), and both registries match the caller's workflow filename. `copier copy` prints a checklist of the steps your answers need. Before the first `v*` tag:

- **PyPI** (`publish_pypi`): Add a trusted publisher for workflow `release.yml` and environment `pypi`. For a project that does not exist on PyPI yet, add it as a [pending publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/). A project that already has this publisher needs no change.
- **crates.io** (`publish_crates_io`): Publish the first version manually with `cargo publish`, then add a trusted publisher for workflow `release.yml` and environment `crates-io`. crates.io only accepts trusted publishers for existing crates.
- **GitHub:** Actions creates the `pypi` and `crates-io` environments on first use. Create them beforehand only to add protection rules such as required reviewers.

Each release tag must equal `v` followed by the crate version in `Cargo.toml`; the release workflow fails before publishing anything if they disagree.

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
python3 scripts/verify_template.py --with-wheel --with-zizmor --with-deny
```

This renders all three canonical variants (`cli-wheel`, `cli-only`, `library`), checks `cargo fmt`, `cargo clippy`, `cargo test`, public and private `cargo doc`, `omnicoach code`, `cargo deny`, `zizmor`, `maturin` wheel/sdist verification across Python `3.10` and `3.14`, and a full `v0.1.0 -> v0.2.0` `copier update` cycle (`--with-deny` requires `cargo-deny` on `PATH` and network access for RustSec advisories).

## Roadmap

Planned incremental improvements and open evaluations:

- [ ] Add optional `cargo-nextest` support in `rust-ci.yml` when repositories need process-per-test isolation, per-test timeouts, or faster test execution on the CI critical path.
- [ ] Audit `cargo-dist` for release distribution ergonomics worth borrowing (shell installers or Homebrew tap hooks) compatible with `zizmor`, SHA-pinning, and PyO3 wheels.
- [ ] Evaluate `cargo-semver-checks` in `rust-ci.yml` for published library crates (`project_type == 'library'` + `publish_crates_io`) and an explicit MSRV policy (`rust-version` + CI verification) with Edition 2024's MSRV-aware `resolver = "3"`.
- [ ] Investigate partial and composable adoption via granular reusable workflow inputs and Copier overlays (dynamic `_subdirectory` with separate `.copier-answers.<overlay>.yml` files, including Renovate multi-answers tracking) for bespoke repositories, stdio MCP scaffolding, and collocated agent `SKILL.md` bundles.
- [ ] Move DAG/catalog-completeness conformance checks into [`omnicoach`](https://github.com/Kajiih/omnicoach) (keeping `tests/architecture_conformance.rs` thin) and evaluate extracting `define_architecture!` into a zero-dependency macro-only crate if the macro evolves frequently across ≥5 active repositories.

## License

MIT. See [LICENSE](LICENSE).
