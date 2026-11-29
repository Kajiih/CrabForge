# Agent Guidelines for CrabForge

## Verification Scope

Before committing changes to `CrabForge`, run the full local verification matrix:

```bash
python3 scripts/verify_template.py --with-wheel
```

If `zizmor` is installed locally, pass `--with-zizmor` as well. When changing a Renovate config, also run the validator that CI runs:

```bash
npx --yes --package renovate@45.4.0 -- renovate-config-validator --strict default.json .github/renovate.json template/.github/renovate.json
```

## Template Invariants

- **Keep the template pure (no Copier `_tasks` or `_migrations` shell scripts):** Downstream Renovate updates must work without `--trust` / `allowScripts`.
- **Keep `zizmor` happy everywhere:**
  - All third-party actions inside `.github/workflows/*.yml` must remain 40-char SHA-pinned with version comments.
  - Never interpolate `${{ inputs.* }}` or `${{ matrix.* }}` directly inside `run:` shell blocks—always pass through `env:`.
  - Never use `secrets: inherit` in caller workflows.
  - Never enable shared Cargo caches (`Swatinem/rust-cache`, `sccache`) in `rust-release.yml`.
- **Preserve Apple Silicon Mach-O signatures:** Never add `strip = "symbols"` to `template/Cargo.toml.jinja` `[profile.release]`. Strip Linux binaries and Linux wheels explicitly in `rust-release.yml`.
- **Every `copier.yml` branch must be covered by `scripts/verify_template.py`:** Whenever adding a prompt or conditional path, add or extend a canonical variant in `VARIANTS` so CI exercises it.

## Update Ownership

Every line a generated project receives has exactly one updater, so `copier update` merges never conflict with Renovate edits:

- **Rendered `ci.yml` and `release.yml` belong to the template.** The template's `.github/renovate.json` stops downstream Renovate from touching them, and CrabForge's own Renovate config scans `template/.github/workflows/*.jinja` so their action pins stay current here.
- **Dependency versions belong to the generated project.** The versions in `template/Cargo.toml.jinja` and the PyO3 crate manifest only seed new projects; downstream Renovate updates them afterwards. Never bump them in a template release, because that edit would conflict with the downstream bumps.
