# CrabForge

Rust project template, reusable GitHub Actions workflows, and Renovate preset for Rust Edition 2024 CLIs and libraries.

CrabForge separates boilerplate into three update layers so downstream repositories stay minimal and drift-free:

- **Referenced (zero drift):** [`.github/workflows/rust-ci.yml`](.github/workflows/rust-ci.yml), [`.github/workflows/rust-release-artifacts.yml`](.github/workflows/rust-release-artifacts.yml), and [`default.json`](default.json) (Renovate preset). Both reusable workflows only build, test, and upload artifacts. Downstream repos hold a thin `ci.yml` caller, a `release.yml` that calls the artifact build (for CLIs) and runs the publishing and attestation jobs, and a minimal Renovate config.
- **Synced via Copier 3-way merge:** Strict `[workspace.lints]` and CLI `[profile.release]` in `Cargo.toml`, `clippy.toml`, `rustfmt.toml`, `deny.toml`, `.github/zizmor.yml`, `LICENSE`, CLI `tests/architecture_conformance.rs`, `AGENTS.md`, `.gitignore`, and optional PyO3/maturin wheel packaging (`crates/<name>-py`, `pyproject.toml`, `tests/wheel`).
- **Scaffolded once (`_skip_if_exists`):** `src/architecture.rs` (compile-time acyclic component DAG via `omnicoach-arch`), `src/lib.rs`, `src/cli.rs` or `src/core.rs`, `src/bin/<name>.rs`, and `README.md`.

## Day-0: Create a New Rust Project

```bash
jj git init --colocate my-project
cd my-project
uvx --from 'copier>=9.4,<10' copier copy https://github.com/Kajiih/CrabForge .
cargo generate-lockfile
```

Every generated repository includes:

- **Edition 2024 + Resolver 3** with strict `[workspace.lints]` (`clippy::pedantic`, `nursery`, `cargo`, `unwrap_used`/`expect_used`/`panic` denied outside tests, `missing_docs`, `unsafe_code = "deny"`).
- **Mandatory Architecture DAG (`omnicoach-arch` + `omnicoach arch`)** (`src/architecture.rs`, enforced fail-closed in `rust-ci.yml`) verifying compile-time topological acyclicity, module coverage, cross-component edges, and `owns_external` crate ownership, plus CLI packaging-surface and `crates/<name>-py` boundary checks in `tests/architecture_conformance.rs`.
- **Optional `cp310-abi3` Python wheel packaging** (enabled by default for CLIs, skipped for libraries) with `maturin`, `ruff` linting and formatting, Apple Silicon Mach-O `LC_CODE_SIGNATURE` preservation, and `pytest tests/wheel` verification across Python `3.10` and `3.14`.
- **`zizmor`-audited CI & Release callers** with `cargo-deny` dependency auditing (`deny.toml`), targeting 3-platform standalone binaries (`x86_64`/`aarch64` static `musl` and Apple Silicon `aarch64` macOS), optional PyO3 wheels (Linux `x86_64`/`aarch64` `manylinux_2_28` and Apple Silicon macOS), SLSA v1.0 release artifact attestations on public CLI repositories (`gh attestation verify <artifact> --repo <owner>/<repo>`), and optional OIDC trusted publishing to PyPI and crates.io.

### Publishing Setup

The generated `.github/workflows/release.yml` runs the publishing and attestation jobs (GitHub Release, SLSA attestations, PyPI, crates.io) itself rather than in a reusable workflow: [PyPI trusted publishing rejects reusable workflows](https://docs.pypi.org/trusted-publishers/troubleshooting/#reusable-workflows-on-github), both registries match the caller's workflow filename, and GitHub artifact attestations bind their OIDC signing identity to `release.yml`. `copier copy` prints a checklist of the steps your answers need. Before the first `v*` tag:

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

With the Renovate GitHub App enabled on your repositories, Renovate also watches `.copier-answers.yml` via [`default.json`](default.json) and opens automated PRs whenever a new CrabForge SemVer tag is published, alongside grouped GitHub Actions SHA-pin and Cargo `dev-dependencies` PRs (with a 7-day release-age cooldown for third-party updates). Renovate leaves the rendered `ci.yml` and `release.yml` alone, because template updates own them; put repository-specific CI jobs in separate workflow files.

## Verifying CrabForge Locally

```bash
omnicoach code scripts/verify_template.py
python3 scripts/verify_template.py --with-wheel --with-zizmor --with-deny
```

This renders all three canonical variants (`cli-wheel`, `cli-only`, `library`), checks their generated layout and Rust/wheel/security gates, and runs a full `v0.1.0 -> v0.2.0` `copier update` cycle. `--with-zizmor` falls back to `uvx zizmor` if `zizmor` is not installed locally; `--with-deny` requires `cargo-deny` on `PATH`; running the matrix requires network access for crates.io (`cargo generate-lockfile` / `cargo publish --dry-run`) and RustSec advisories. When changing Renovate configs, also run the validator command in [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

## Roadmap

Planned improvements and open evaluations are tracked in [GitHub Issues](https://github.com/Kajiih/CrabForge/issues).

## License

MIT. See [LICENSE](LICENSE).
