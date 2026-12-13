# Agent Guidelines for CrabForge

## Verification Scope

Before committing changes to `CrabForge`, run the full local verification matrix:

<!-- TODO: I feel like this is repeating the readme, is it ricr? -->
```bash
omnicoach code scripts/verify_template.py
python3 scripts/verify_template.py --with-wheel --with-zizmor --with-deny
```

`--with-zizmor` falls back to `uvx zizmor` if `zizmor` is not installed locally; `--with-deny` requires `cargo-deny` on `PATH` and network access to fetch the RustSec advisory database. When changing a Renovate config, also run the validator that CI runs:

```bash
npx --yes --package renovate@45.4.0 -- renovate-config-validator --strict default.json .github/renovate.json template/.github/renovate.json
```

## Template Invariants

- **Keep the template pure (no Copier `_tasks` or `_migrations` shell scripts):** Downstream Renovate updates must work without `--trust` / `allowScripts`.
- **Keep `zizmor` happy everywhere:**
  - All third-party actions in `.github/workflows/*.yml` and `template/.github/workflows/*.jinja` must remain 40-char SHA-pinned with version comments.
  - Never interpolate `${{ inputs.* }}` or `${{ matrix.* }}` directly inside `run:` shell blocks—always pass through `env:`.
  - Never use `secrets: inherit` in caller workflows.
  - Never enable shared Cargo caches (`Swatinem/rust-cache`, `sccache`) in `rust-release-artifacts.yml` or the template's `release.yml.jinja`.
- **Keep reusable workflows side-effect free:** `rust-ci.yml` and `rust-release-artifacts.yml` only build, test, and upload artifacts under `contents: read`. Publishing jobs belong in the template's `release.yml.jinja`, which explains why. The publishing steps stay inline rather than in composite actions, because the template already delivers them through `copier update` and they are short; extract them only if they grow or projects need to customize them.
- **Preserve Apple Silicon Mach-O signatures:** Never add `strip = "symbols"` to `template/Cargo.toml.jinja` `[profile.release]`. Strip Linux binaries and Linux wheels explicitly in `rust-release-artifacts.yml`.
- **Every `copier.yml` branch must be covered by `scripts/verify_template.py`:** Whenever adding a prompt or conditional path, add or extend a canonical variant in `VARIANTS` so CI exercises it.

## Update Ownership

Every line a generated project receives has exactly one updater, so `copier update` merges never conflict with Renovate edits:

- **Rendered `ci.yml` and `release.yml` belong to the template.** The template's `.github/renovate.json` stops downstream Renovate from touching them, and CrabForge's own Renovate config scans `template/.github/workflows/*.jinja` so their action pins stay current here.
- **Dependency versions belong to the generated project.** The versions in `template/Cargo.toml.jinja`, the PyO3 crate manifest, and `pyproject.toml` only seed new projects; downstream Renovate updates them afterwards. Never bump them in a template release, because that edit would conflict with the downstream bumps.
