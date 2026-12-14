# Agent Guidelines for CrabForge

## Verification Scope

Before committing changes to `CrabForge`, run the local verification matrix in [README.md](README.md#verifying-crabforge-locally), and run the Renovate config validator in [.github/workflows/ci.yml](.github/workflows/ci.yml) when changing any Renovate config.

## Template Invariants

- **Keep the template pure (no Copier `_tasks` or `_migrations` shell scripts):** Downstream Renovate updates must work without `--trust` / `allowScripts`.
- **Keep `zizmor` happy everywhere:**
  - All third-party actions in `.github/workflows/*.yml` and `template/.github/workflows/*.jinja` must remain 40-char SHA-pinned with version comments.
  - Never interpolate `${{ inputs.* }}` or `${{ matrix.* }}` directly inside `run:` shell blocks—always pass through `env:`.
  - Never use `secrets: inherit` in caller workflows.
  - Never enable shared Cargo caches (`Swatinem/rust-cache`, `sccache`) in `rust-release-artifacts.yml` or the template's `release.yml.jinja`.
- **Keep reusable workflows side-effect free:** `rust-ci.yml` and `rust-release-artifacts.yml` only build, test, and upload artifacts under `contents: read`. Publishing and attestation jobs belong in the template's `release.yml.jinja`, which explains why. The publishing steps stay inline rather than in composite actions, because the template already delivers them through `copier update` and they are short; extract them only if they grow or projects need to customize them.
- **Preserve Apple Silicon Mach-O signatures:** Never add `strip = "symbols"` to `template/Cargo.toml.jinja` `[profile.release]`. Strip Linux binaries and Linux wheels explicitly in `rust-release-artifacts.yml`.
- **Every `copier.yml` branch must be covered by `scripts/verify_template.py`:** Whenever adding a prompt or conditional path, add or extend a canonical variant in `VARIANTS` so CI exercises it.

## Update Ownership

Every line a generated project receives has exactly one updater, so `copier update` merges never conflict with Renovate edits:

- **Rendered `ci.yml` and `release.yml` belong to the template.** The template's `.github/renovate.json` stops downstream Renovate from touching them, and CrabForge's own Renovate config scans `template/.github/workflows/*.jinja` so their action pins stay current here.
- **Dependency versions belong to the generated project.** The versions in `template/Cargo.toml.jinja`, the PyO3 crate manifest, and `pyproject.toml` only seed new projects; downstream Renovate updates them afterwards. Never bump them in a template release, because that edit would conflict with the downstream bumps.
