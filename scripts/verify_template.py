#!/usr/bin/env python3
"""Render and verify all CrabForge template variants and Day-2 Copier updates."""

# omni:disable-file [repeated-literal] -- CLI flags, git arguments, and fixture paths read clearest inline in a verification harness

from __future__ import annotations

import argparse
import dataclasses
import datetime
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Iterable, Mapping, Sequence

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
COMMAND_TIMEOUT = datetime.timedelta(minutes=10)
MATURIN_SPEC = "maturin>=1.15,<2.0"
OMNICOACH_SPEC = "omnicoach>=0.10,<0.11"
RUFF_SPEC = "ruff>=0.17,<0.18"

COMMON_EXPECTED_PRESENT: tuple[str, ...] = (
    ".copier-answers.yml",
    ".github/renovate.json",
    ".github/zizmor.yml",
    ".github/workflows/ci.yml",
    ".github/workflows/release.yml",
    "deny.toml",
    "rustfmt.toml",
    "src/architecture.rs",
)


@dataclasses.dataclass(frozen=True, slots=True)
class VerifyOptions:
    """Verification gates enabled for a template matrix run."""

    with_wheel: bool = False
    with_zizmor: bool = False
    with_deny: bool = False


@dataclasses.dataclass(frozen=True, slots=True)
class Variant:
    """One canonical CrabForge template variant to render and verify."""

    name: str
    answers: Mapping[str, str | bool]
    expected_present: Sequence[str]
    expected_absent: Sequence[str]


VARIANTS: tuple[Variant, ...] = (
    Variant(
        name="cli-wheel",
        answers={
            "package_name": "demo-config-sync",
            "description": "Demo CLI with Python wheel packaging",
            "project_type": "cli",
            "python_wheel": True,
            "github_owner": "Kajiih",
            "github_repo": "demo-config-sync",
            "author_name": "Julian Paquerot",
            "license": "MIT OR Apache-2.0",
            "publish_crates_io": True,
            "publish_pypi": True,
        },
        expected_present=(
            "pyproject.toml",
            "crates/demo-config-sync-py/Cargo.toml",
            "crates/demo-config-sync-py/src/lib.rs",
            "src/cli.rs",
            "src/bin/demo-config-sync.rs",
            "tests/architecture_conformance.rs",
            "tests/wheel/conftest.py",
            "tests/wheel/test_wheel.py",
        ),
        expected_absent=("src/core.rs",),
    ),
    Variant(
        name="cli-only",
        answers={
            "package_name": "demo-bin",
            "description": "Demo standalone CLI without Python wheel",
            "project_type": "cli",
            "python_wheel": False,
            "github_owner": "Kajiih",
            "github_repo": "demo-bin",
            "author_name": "Julian Paquerot",
            "license": "Apache-2.0",
            "publish_crates_io": False,
        },
        expected_present=(
            "src/cli.rs",
            "src/bin/demo-bin.rs",
            "tests/architecture_conformance.rs",
        ),
        expected_absent=(
            "pyproject.toml",
            "crates",
            "tests/wheel",
            "src/core.rs",
        ),
    ),
    Variant(
        name="library",
        answers={
            "package_name": "demo-lib",
            "description": "Demo Rust library crate",
            "project_type": "library",
            "github_owner": "Kajiih",
            "github_repo": "demo-lib",
            "author_name": "Julian Paquerot",
            "license": "MIT",
            "publish_crates_io": True,
        },
        expected_present=("src/core.rs",),
        expected_absent=(
            "pyproject.toml",
            "crates",
            "tests",
            "src/cli.rs",
            "src/bin",
        ),
    ),
)


def main() -> int:
    """Parse CLI flags and run the template matrix, deny, wheel, zizmor, and Day-2 update checks."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--with-wheel",
        action="store_true",
        help="Also build release binary, maturin wheel/sdist, and run pytest tests/wheel.",
    )
    parser.add_argument(
        "--with-zizmor",
        action="store_true",
        help="Run `zizmor --offline --strict-collection` on CrabForge and every rendered project.",
    )
    parser.add_argument(
        "--with-deny",
        action="store_true",
        help="Run `cargo deny --workspace --locked check` on every rendered project.",
    )
    args = parser.parse_args()
    options = VerifyOptions(
        with_wheel=args.with_wheel,
        with_zizmor=args.with_zizmor,
        with_deny=args.with_deny,
    )

    if options.with_deny and shutil.which("cargo-deny") is None:
        raise SystemExit(
            "--with-deny requires `cargo-deny` on PATH "
            "(install via `cargo binstall cargo-deny` or `cargo install --locked cargo-deny`)"
        )

    if options.with_zizmor:
        print("[zizmor] Auditing CrabForge workflows", flush=True)
        _run([*_zizmor_cmd(), "."], cwd=REPO_ROOT)

    print("[1/3] Rendering and verifying template variants", flush=True)
    with tempfile.TemporaryDirectory(prefix="crabforge-verify-") as tmp:
        workspace_root = pathlib.Path(tmp)
        tmpl_repo = _snapshot_template_repo(workspace_root)
        _verify_rejected_answers(tmpl_repo=tmpl_repo, workspace_root=workspace_root)
        for variant in VARIANTS:
            _verify_variant(
                variant=variant,
                tmpl_repo=tmpl_repo,
                workspace_root=workspace_root,
                options=options,
            )
        _verify_copier_update(tmpl_repo=tmpl_repo, workspace_root=workspace_root)
        _verify_untagged_ref(tmpl_repo=tmpl_repo, workspace_root=workspace_root)

    print("All CrabForge template checks passed!", flush=True)
    return 0


def _snapshot_template_repo(workspace_root: pathlib.Path) -> pathlib.Path:
    """Create a clean tagged git snapshot of the live CrabForge working tree."""
    tmpl_repo = workspace_root / "template-origin"
    shutil.copytree(
        REPO_ROOT,
        tmpl_repo,
        ignore=shutil.ignore_patterns(
            ".git",
            ".jj",
            "target",
            "dist",
            "__pycache__",
            ".pytest_cache",
            ".ruff_cache",
            ".rumdl_cache",
            ".venv",
            "scratch",
        ),
    )
    _git(["init", "-b", "main"], cwd=tmpl_repo)
    _git(["add", "."], cwd=tmpl_repo)
    _git(["commit", "-m", "v0.1.0"], cwd=tmpl_repo)
    _git(["tag", "v0.1.0"], cwd=tmpl_repo)
    return tmpl_repo


def _verify_variant(
    *,
    variant: Variant,
    tmpl_repo: pathlib.Path,
    workspace_root: pathlib.Path,
    options: VerifyOptions,
) -> None:
    """Render one CrabForge variant and run Rust, omnicoach, deny, zizmor, and wheel checks.

    Args:
        variant: Template variant answers and expected filesystem layout.
        tmpl_repo: Local tagged Git snapshot of the CrabForge template repository.
        workspace_root: Temporary directory under which the variant is rendered.
        options: Verification gates enabled for this variant (`with_wheel`, `with_zizmor`, `with_deny`).
    """
    print(f"[variant: {variant.name}] Rendering and verifying", flush=True)
    dest = workspace_root / variant.name
    copy_output = _copier_copy(variant.answers, src=tmpl_repo, dest=dest)

    _assert_layout(dest, variant)
    _assert_setup_checklist(copy_output, variant)
    license_text = (dest / "LICENSE").read_text(encoding="utf-8")
    _assert_clean_newlines(license_text, f"[{variant.name}] LICENSE")
    if variant.answers["license"] == "MIT OR Apache-2.0":
        if "MIT License" not in license_text or "Apache License" not in license_text:
            raise SystemExit(
                f"[{variant.name}] Dual license missing MIT or Apache-2.0 text"
            )

    _run(["cargo", "generate-lockfile"], cwd=dest)
    _run(["cargo", "fmt", "--check"], cwd=dest)
    # Also verify standalone rustfmt picks up rustfmt.toml (Edition 2024 let-chains in python_wheel conformance tests).
    if variant.answers.get("python_wheel"):
        _run(["rustfmt", "--check", "tests/architecture_conformance.rs"], cwd=dest)
    _run(
        [
            "cargo",
            "clippy",
            "--workspace",
            "--all-targets",
            "--locked",
            "--",
            "-D",
            "warnings",
        ],
        cwd=dest,
    )
    _run(["cargo", "test", "--workspace", "--locked"], cwd=dest)
    doc_env = {"RUSTDOCFLAGS": "-D warnings"}
    _run(
        ["cargo", "doc", "--workspace", "--no-deps", "--locked"],
        cwd=dest,
        extra_env=doc_env,
    )
    _run(
        [
            "cargo",
            "doc",
            "--workspace",
            "--no-deps",
            "--document-private-items",
            "--locked",
        ],
        cwd=dest,
        extra_env=doc_env,
    )
    _run([*_omnicoach_cmd(), "code"], cwd=dest)
    _run([*_omnicoach_cmd(), "arch"], cwd=dest)
    if variant.answers.get("python_wheel"):
        _run([*_ruff_cmd(), "check", "--no-cache", "."], cwd=dest)
        _run([*_ruff_cmd(), "format", "--check", "--no-cache", "."], cwd=dest)

    if variant.answers["publish_crates_io"]:
        _run(["cargo", "publish", "--dry-run", "--locked", "--allow-dirty"], cwd=dest)

    if options.with_deny:
        _run(["cargo", "deny", "--workspace", "--locked", "check"], cwd=dest)

    if options.with_zizmor:
        _run([*_zizmor_cmd(), "."], cwd=dest)

    if options.with_wheel and variant.answers.get("python_wheel"):
        _verify_wheel_build(dest, str(variant.answers["package_name"]))


def _assert_setup_checklist(copy_output: str, variant: Variant) -> None:
    """Assert the post-copy checklist lists exactly the setup steps the answers need."""
    expected_steps = {
        "cargo generate-lockfile": True,
        "environment pypi": bool(variant.answers.get("publish_pypi", False)),
        "environment crates-io": bool(variant.answers["publish_crates_io"]),
    }
    for step, expected in expected_steps.items():
        if (step in copy_output) != expected:
            raise SystemExit(
                f"[{variant.name}] setup checklist `{step}` presence should be {expected}"
            )


def _assert_layout(dest: pathlib.Path, variant: Variant) -> None:
    """Assert expected paths, workflow refs, release jobs, deny.toml, and pyproject metadata."""
    for rel in (*COMMON_EXPECTED_PRESENT, *variant.expected_present):
        if not (dest / rel).exists():
            raise SystemExit(f"[{variant.name}] Missing expected path: {rel}")
    for rel in variant.expected_absent:
        if (dest / rel).exists():
            raise SystemExit(f"[{variant.name}] Unexpected path exists: {rel}")

    workflows = dest / ".github" / "workflows"
    ci_text = (workflows / "ci.yml").read_text(encoding="utf-8")
    release_text = (workflows / "release.yml").read_text(encoding="utf-8")
    is_cli = variant.answers["project_type"] == "cli"
    expected_refs = {
        "ci.yml": (ci_text, True),
        "release.yml": (release_text, is_cli),
    }
    for workflow, (text, calls_crabforge) in expected_refs.items():
        if "${{" not in text:
            raise SystemExit(
                f"[{variant.name}] {workflow} lost GitHub Actions expressions"
            )
        refs = re.findall(r"Kajiih/CrabForge/\S+@(\S+)", text)
        if bool(refs) != calls_crabforge or any(ref != "v0.1.0" for ref in refs):
            raise SystemExit(
                f"[{variant.name}] {workflow} has unexpected CrabForge refs: {refs}"
            )

    ci_lines = {line.strip() for line in ci_text.splitlines()}
    for gate in (
        "check_omnicoach: true",
        "check_omnicoach_arch: true",
        "check_deny: true",
    ):
        if gate not in ci_lines:
            raise SystemExit(f"[{variant.name}] ci.yml missing `{gate}`")

    rustfmt_config = tomllib.loads((dest / "rustfmt.toml").read_text(encoding="utf-8"))
    if rustfmt_config != {"edition": "2024"}:
        raise SystemExit(f'[{variant.name}] rustfmt.toml must declare edition = "2024"')

    release_jobs = {
        "attest-release:": is_cli,
        "publish-pypi:": bool(variant.answers.get("publish_pypi", False)),
        "publish-crates:": bool(variant.answers["publish_crates_io"]),
    }
    for job, expected in release_jobs.items():
        if (job in release_text) != expected:
            raise SystemExit(
                f"[{variant.name}] release.yml `{job}` presence should be {expected}"
            )

    deny_text = (dest / "deny.toml").read_text(encoding="utf-8")
    _assert_clean_newlines(deny_text, f"[{variant.name}] deny.toml")
    deny_config = tomllib.loads(deny_text)
    has_targets = bool(deny_config.get("graph", {}).get("targets"))
    if has_targets != is_cli:
        raise SystemExit(
            f"[{variant.name}] deny.toml [graph].targets presence should be {is_cli}"
        )

    if variant.answers.get("python_wheel"):
        _assert_pyproject(dest, variant)


def _assert_pyproject(dest: pathlib.Path, variant: Variant) -> None:
    """Assert the rendered `pyproject.toml` sets PEP 639 license, pytest, Ruff, and uv defaults."""
    pyproject = tomllib.loads((dest / "pyproject.toml").read_text(encoding="utf-8"))
    project = pyproject.get("project", {})
    expected_license = str(variant.answers["license"])
    if project.get("license") != expected_license:
        raise SystemExit(
            f"[{variant.name}] pyproject.toml license must be {expected_license!r}"
        )
    if project.get("license-files") != ["LICENSE"]:
        raise SystemExit(
            f"[{variant.name}] pyproject.toml license-files must be ['LICENSE']"
        )
    if "license" in project.get("dynamic", []):
        raise SystemExit(
            f"[{variant.name}] pyproject.toml must not list 'license' as dynamic"
        )
    if any(
        classifier.startswith("License ::")
        for classifier in project.get("classifiers", [])
    ):
        raise SystemExit(
            f"[{variant.name}] pyproject.toml must not emit legacy License :: classifiers"
        )
    tools = pyproject.get("tool", {})
    include = tools.get("maturin", {}).get("include", [])
    if any(
        (entry.get("path") if isinstance(entry, dict) else entry) == "LICENSE"
        for entry in include
    ):
        raise SystemExit(
            f"[{variant.name}] pyproject.toml tool.maturin.include must not duplicate LICENSE"
        )
    if tools.get("pytest", {}).get("ini_options", {}).get("testpaths") != ["tests"]:
        raise SystemExit(
            f"[{variant.name}] pyproject.toml must set [tool.pytest.ini_options] testpaths = ['tests']"
        )
    if tools.get("ruff", {}).get("line-length") != 100:
        raise SystemExit(
            f"[{variant.name}] pyproject.toml must set [tool.ruff] line-length = 100"
        )
    if tools.get("uv", {}).get("managed") is not False:
        raise SystemExit(
            f"[{variant.name}] pyproject.toml must set [tool.uv] managed = false"
        )


def _assert_clean_newlines(text: str, label: str) -> None:
    if text.startswith("\n") or not text.endswith("\n") or text.endswith("\n\n"):
        raise SystemExit(f"{label} must start cleanly and end with a single newline")


def _verify_wheel_build(dest: pathlib.Path, pkg_name: str) -> None:
    """Verify ambient uv/pytest behavior, then build and test the wheel and sdist for `pkg_name`."""
    pytest_base = [
        "uv",
        "run",
        "--no-project",
        "--with",
        "pytest>=8.3,<10",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
    ]
    # Ambient `uv run` must not invoke maturin or create `.venv` / `uv.lock`.
    _run(["uv", "run", "python", "-c", "pass"], cwd=dest)
    for unwanted in (".venv", "uv.lock"):
        if (dest / unwanted).exists():
            raise SystemExit(
                f"Ambient `uv run` unexpectedly created `{unwanted}` with [tool.uv] managed = false"
            )
    # Ambient bare `pytest` ignores tests/wheel (exit 5: no tests collected),
    # while still running sibling unit tests under `tests/`.
    _run(pytest_base, cwd=dest, expected_exit_code=5)
    smoke_test = dest / "tests" / "test_smoke.py"
    smoke_test.write_text(
        "def test_smoke() -> None:\n    assert True\n", encoding="utf-8"
    )
    try:
        _run(pytest_base, cwd=dest)
    finally:
        smoke_test.unlink(missing_ok=True)
    # Explicit `pytest tests/wheel` without artifact flags must fail closed with UsageError.
    missing_flags_out = _run(
        [*pytest_base, "tests/wheel"],
        cwd=dest,
        expect_failure=True,
        capture=True,
    )
    if (
        "at least one of --wheel-dir or --sdist-dir is required"
        not in missing_flags_out
    ):
        raise SystemExit(
            "Explicit `pytest tests/wheel` without flags must fail closed with UsageError"
        )
    _run(["cargo", "build", "--locked", "--release", "--bin", pkg_name], cwd=dest)
    _run(
        [
            "uvx",
            "--from",
            MATURIN_SPEC,
            "maturin",
            "build",
            "--release",
            "--locked",
            "--out",
            "dist/wheels",
        ],
        cwd=dest,
    )
    _run(
        [
            "uvx",
            "--from",
            MATURIN_SPEC,
            "maturin",
            "sdist",
            "--out",
            "dist/sdist",
        ],
        cwd=dest,
    )
    _run(
        [
            *pytest_base,
            "tests/wheel",
            "--wheel-dir",
            "dist/wheels",
            "--sdist-dir",
            "dist/sdist",
            "--reference-binary",
            f"target/release/{pkg_name}",
            "--python",
            "3.10",
            "--python",
            "3.14",
        ],
        cwd=dest,
    )


def _verify_copier_update(
    *, tmpl_repo: pathlib.Path, workspace_root: pathlib.Path
) -> None:
    """Verify Day-2 `copier update` propagates template changes without overwriting user files."""
    print("[2/3] Verifying Day-2 copier update preserves user-owned files", flush=True)
    project = workspace_root / "update-target"
    project.mkdir()
    _git(["init", "-b", "main"], cwd=project)

    update_variant = _variant("cli-only")
    _copier_copy(update_variant.answers, src=tmpl_repo, dest=project)

    package_name = str(update_variant.answers["package_name"])
    user_owned_templates = {
        "README.md": "template/README.md.jinja",
        "src/architecture.rs": "template/src/architecture.rs.jinja",
        "src/lib.rs": "template/src/lib.rs.jinja",
        "src/cli.rs": "template/src/{% if project_type == 'cli' %}cli.rs{% endif %}.jinja",
        f"src/bin/{package_name}.rs": (
            "template/src/{% if project_type == 'cli' %}bin{% endif %}/{{ package_name }}.rs.jinja"
        ),
    }
    user_owned_contents: dict[str, str] = {}
    for project_rel in user_owned_templates:
        target_path = project / project_rel
        custom_text = (
            target_path.read_text(encoding="utf-8")
            + f"\n// Custom marker for {project_rel}\n"
        )
        target_path.write_text(custom_text, encoding="utf-8")
        user_owned_contents[project_rel] = custom_text
    deny_path = project / "deny.toml"
    deny_ignore_entry = (
        'ignore = [{ id = "RUSTSEC-0000-0000", reason = "downstream test exception" }]'
    )
    deny_orig = deny_path.read_text(encoding="utf-8")
    if 'unsound = "workspace"\n' not in deny_orig:
        raise SystemExit('Expected `unsound = "workspace"` in rendered deny.toml')
    deny_path.write_text(
        deny_orig.replace(
            'unsound = "workspace"\n',
            f'unsound = "workspace"\n{deny_ignore_entry}\n',
            1,
        ),
        encoding="utf-8",
    )
    _git(["add", "."], cwd=project)
    _git(["commit", "-m", "Initial project + user edits"], cwd=project)

    clippy_tmpl = tmpl_repo / "template" / "clippy.toml"
    clippy_tmpl.write_text(
        clippy_tmpl.read_text(encoding="utf-8") + "\n# Updated in v0.2.0\n",
        encoding="utf-8",
    )
    deny_tmpl = tmpl_repo / "template" / "deny.toml.jinja"
    deny_tmpl.write_text(
        deny_tmpl.read_text(encoding="utf-8") + "# Updated in v0.2.0\n",
        encoding="utf-8",
    )
    for template_rel in user_owned_templates.values():
        skipped_template = tmpl_repo / template_rel
        skipped_template.write_text(
            skipped_template.read_text(encoding="utf-8") + "\n// Updated in v0.2.0\n",
            encoding="utf-8",
        )
    _git(["add", "."], cwd=tmpl_repo)
    _git(["commit", "-m", "v0.2.0"], cwd=tmpl_repo)
    _git(["tag", "v0.2.0"], cwd=tmpl_repo)

    _run([*_copier_cmd(), "update", "--defaults", "--skip-answered"], cwd=project)

    if "# Updated in v0.2.0" not in (project / "clippy.toml").read_text(
        encoding="utf-8"
    ):
        raise SystemExit("copier update did not propagate upstream clippy.toml change")
    merged_deny = deny_path.read_text(encoding="utf-8")
    if "<<<<<<<" in merged_deny or "# Updated in v0.2.0" not in merged_deny:
        raise SystemExit(
            "copier update did not cleanly merge upstream deny.toml change"
        )
    merged_deny_config = tomllib.loads(merged_deny)
    merged_ignores = merged_deny_config.get("advisories", {}).get("ignore", [])
    if not any(
        isinstance(entry, dict) and entry.get("id") == "RUSTSEC-0000-0000"
        for entry in merged_ignores
    ):
        raise SystemExit("copier update dropped downstream deny.toml advisory ignore")
    for project_rel, expected_content in user_owned_contents.items():
        if (project / project_rel).read_text(encoding="utf-8") != expected_content:
            raise SystemExit(f"copier update overwrote user-owned {project_rel}")
    if "@v0.2.0" not in (project / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    ):
        raise SystemExit(
            "copier update did not advance reusable workflow ref to @v0.2.0"
        )


def _verify_untagged_ref(
    *, tmpl_repo: pathlib.Path, workspace_root: pathlib.Path
) -> None:
    """Verify a copy from an untagged template commit calls the reusable workflows at `main`."""
    print("[3/3] Verifying untagged template copies fall back to @main", flush=True)
    readme = tmpl_repo / "README.md"
    readme.write_text(
        readme.read_text(encoding="utf-8") + "\nUntagged change.\n", encoding="utf-8"
    )
    _git(["commit", "-am", "untagged change"], cwd=tmpl_repo)

    project = workspace_root / "untagged-target"
    _copier_copy(
        _variant("library").answers,
        src=tmpl_repo,
        dest=project,
        extra_args=("--vcs-ref=HEAD",),
    )
    ci_text = (project / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    if "rust-ci.yml@main\n" not in ci_text:
        raise SystemExit(
            "copy from an untagged commit must call CrabForge workflows at @main"
        )


def _verify_rejected_answers(
    *, tmpl_repo: pathlib.Path, workspace_root: pathlib.Path
) -> None:
    """Verify `copier.yml` rejects wheel and PyPI answers the project type cannot use."""
    cli_only = _variant("cli-only")
    library = _variant("library")
    invalid_answers = {
        "library-with-wheel": {**library.answers, "python_wheel": True},
        "pypi-without-wheel": {**cli_only.answers, "publish_pypi": True},
    }
    for name, answers in invalid_answers.items():
        dest = workspace_root / f"rejected-{name}"
        _copier_copy(answers, src=tmpl_repo, dest=dest, expect_failure=True)


def _variant(name: str) -> Variant:
    for variant in VARIANTS:
        if variant.name == name:
            return variant
    raise KeyError(f"Unknown template variant: {name}")


def _copier_copy(
    answers: Mapping[str, str | bool],
    *,
    src: pathlib.Path,
    dest: pathlib.Path,
    extra_args: Iterable[str] = (),
    expect_failure: bool = False,
) -> str:
    cmd = [*_copier_cmd(), "copy", "--defaults", *extra_args]
    for key, value in answers.items():
        rendered_val = str(value).lower() if isinstance(value, bool) else str(value)
        cmd.extend(["--data", f"{key}={rendered_val}"])
    cmd.extend([str(src), str(dest)])
    return _run(cmd, cwd=dest.parent, expect_failure=expect_failure, capture=True)


def _git(args: Iterable[str], *, cwd: pathlib.Path) -> None:
    _run(
        [
            "git",
            "-c",
            "user.name=CrabForge Test",
            "-c",
            "user.email=test@crabforge.local",
            *args,
        ],
        cwd=cwd,
    )


def _copier_cmd() -> Sequence[str]:
    if shutil.which("copier"):
        return ("copier",)
    return ("uvx", "--from", "copier>=9.4,<10", "copier")


def _omnicoach_cmd() -> Sequence[str]:
    if shutil.which("omnicoach"):
        return ("omnicoach",)
    return ("uvx", "--from", OMNICOACH_SPEC, "omnicoach")


def _ruff_cmd() -> Sequence[str]:
    if shutil.which("ruff"):
        return ("ruff",)
    return ("uvx", "--from", RUFF_SPEC, "ruff")


def _zizmor_cmd() -> Sequence[str]:
    zizmor = ("zizmor",) if shutil.which("zizmor") else ("uvx", "zizmor")
    return (*zizmor, "--offline", "--strict-collection")


def _run(
    cmd: Sequence[str],
    *,
    cwd: pathlib.Path,
    extra_env: Mapping[str, str] | None = None,
    expect_failure: bool = False,
    expected_exit_code: int | None = None,
    capture: bool = False,
) -> str:
    """Run `cmd` and return its combined output when `capture` is set.

    Args:
        cmd: Command and arguments to run.
        cwd: Working directory for the command.
        extra_env: Environment variables added to the inherited environment.
        expect_failure: When true, require a non-zero exit instead of success.
        expected_exit_code: When set, require this exact exit code (mutually exclusive with
            `expect_failure=True`).
        capture: When true, collect stdout and stderr, echo them after the command exits, and
            return them; otherwise stream output live and return an empty string.

    Raises:
        ValueError: Both `expect_failure=True` and `expected_exit_code` were specified.
        SystemExit: The command did not exit as expected.
    """
    if expect_failure and expected_exit_code is not None:
        raise ValueError("Pass either expect_failure or expected_exit_code, not both")
    env = os.environ.copy()
    env.setdefault("CARGO_NET_RETRY", "10")
    if extra_env:
        env.update(extra_env)
    print(f"  $ {' '.join(cmd)}", flush=True)
    completed = subprocess.run(
        cmd,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT if capture else None,
        text=True,
        timeout=COMMAND_TIMEOUT.total_seconds(),
        check=False,
    )
    output = completed.stdout or ""
    print(output, end="", flush=True)
    if expected_exit_code is not None:
        if completed.returncode != expected_exit_code:
            raise SystemExit(
                f"Expected exit code {expected_exit_code} (got {completed.returncode}) in {cwd}: "
                f"{' '.join(cmd)}"
            )
    elif (completed.returncode != 0) != expect_failure:
        expectation = "fail" if expect_failure else "succeed"
        raise SystemExit(
            f"Expected command to {expectation} (exit {completed.returncode}) in {cwd}: {' '.join(cmd)}"
        )
    return output


if __name__ == "__main__":
    sys.exit(main())
