<!-- Implementation groups (sequential, one worktree):
Group A: 1.1, 1.2, 1.3, 1.4, 2.1, 2.2 — speq-implementer-agent
Group B: 2.3, 3.1, 3.2, 3.3, 3.4 — speq-implementer-agent
Group C: 4.1, 4.2, 4.3 — speq-implementer-agent
Group D: 5.1, 5.2, 5.3, 5.4, 5.5 — speq-implementer-agent
Group E: 6.1, 6.2, 6.3 — orchestrator verification
-->

## 1. Dependencies & Version Migration

- [x] 1.1 Bump `exasol-toolbox` to `>=11.0.0,<12` in `pyproject.toml` and run `uv lock && uv sync` to verify clean resolution
- [x] 1.2 Export `__version__ = version("dbt-exasol")` in `dbt/adapters/exasol/__init__.py` (fallback `"unknown"` on `PackageNotFoundError`), source `dbt/adapters/exasol/__version__.py` from `importlib.metadata` (dbt-core imports that module and reads `.version`), delete `dbt/adapters/exasol/version.py`, and update `tests/unit/test_impl.py` to drop the legacy `version.py` sync test
- [x] 1.3 Remove `version_filepath` from `noxconfig.py::Config`, remove `dbt/adapters/exasol/version.py` from coverage omissions in `pyproject.toml`, and drop the stale `version.py` exclusion from `sonar-project.properties`
- [x] 1.4 Remove `_version(session, Mode.Check)` and obsolete `_version` import from `noxfile.py`

## 2. Project Config & Matrix Dimensions

- [x] 2.1 Add `@computed_field` property `python_version` and `exasol_version` to `Config` in `noxconfig.py`
- [x] 2.2 Add `@computed_field` property `has_documentation -> bool` returning `False` in `noxconfig.py`
- [x] 2.3 Verify `uv run nox -s matrix:generate -- python_version` and `uv run nox -s matrix:generate -- python_version exasol_version` return valid JSON outputs

## 3. Noxfile API Migration

- [x] 3.1 Migrate `_context` import in `noxfile.py` to `_unit_test_context` and `_integration_test_context`
- [x] 3.2 Update `unit_tests`, `coverage`, and `coverage_unit` sessions to use `_unit_test_context(session, ...)`
- [x] 3.3 Update `integration_tests` and `coverage_integration` sessions to use `_integration_test_context(session, ...)`
- [x] 3.4 Remove `.lint.txt` handling from `noxfile.py::artifacts_copy`

## 4. Workflow Security Auditing (Zizmor)

- [x] 4.1 Create `.zizmor.yml` with pinning policies allowing referential pins for `actions/*`, `exasol/*`, `astral-sh/*`, `jdx/*`, `dorny/*`
- [x] 4.2 Verify `uv run nox -s workflow:audit` passes with 0 findings across repository workflows (re-verified after 4.4 and group D)
- [x] 4.3 Update `mise.toml` and `AGENTS.md` check commands to include `workflow:audit`
- [x] 4.4 In `.github/workflows/release.yml`, restore `uv publish --token ${{ secrets.PYPI_TOKEN }}` with a documented `# zizmor: ignore[...]` comment, drop `id-token: write`, and remove the job-level `cache-mode: none` key (restored in R15)

## 5. CI/CD Workflow Pipeline Updates

- [x] 5.1 Update `.github/workflows/ci.yml` `setup` job to use `matrix:generate` with singular keys and fast matrix branching, and revert the `workflow_dispatch` inputs `python-version` and `db-version` from `type: choice` to plain strings (hardcoded options go stale; the env indirection already satisfies zizmor)
- [x] 5.2 Update `checks` job in `ci.yml` to use `matrix.python_version`, run `workflow:audit`, and remove `.lint.txt` upload
- [x] 5.3 Update `integration` job in `ci.yml` to consume `matrix.python_version` and `matrix.exasol_version`, forwarding `--db-version ${{ matrix.exasol_version }}`
- [x] 5.4 Update `report` job artifact download/combine globs to match multi-dimensional integration coverage names
- [x] 5.5 Add explicit least-privilege `permissions:` across jobs in `ci.yml` to satisfy zizmor audit (group C added top-level `permissions: {}` and `contents: read` per job; verify and widen only where a job needs it)

## 6. End-to-End Verification

- [x] 6.1 Run full check suite (`mise run check` / `uv run nox -s format:check lint:code lint:security lint:typing workflow:audit`) and verify green (offline zizmor audit green; online audits blocked by sandbox TLS, see verification-report.md)
- [x] 6.2 Run unit tests with coverage (`uv run nox -s test:unit -- --coverage`) and verify green
- [x] 6.3 Validate OpenSpec change with `openspec validate update-build-matrix`

## Phase 4: Review Fixes

- [x] R1 In `dbt/adapters/exasol/__init__.py`, move the version-import rationale from the comment block into the module docstring and delete the comment block, keeping the relative `from .__version__ import VERSION as __version__` after the other adapter imports
- [x] R2 In `dbt/adapters/exasol/__version__.py`, delete the docstring on `_resolve_version`, delete the inline comments above `version`, and delete the `# noqa: F811` from `version = VERSION`, keeping the module docstring, `DISTRIBUTION_NAME`, `UNKNOWN_VERSION`, and the `PackageNotFoundError` fallback
- [x] R3 In `tests/unit/test_impl.py`, delete `test_unknown_fallback_when_package_metadata_is_missing` and the four helpers `_copy_adapter_package`, `_import_uninstalled_adapter`, `_active_coverage_data_file`, `_merge_subprocess_coverage`; add a patch-based test that raises `PackageNotFoundError("dbt-exasol")` from `dbt.adapters.exasol.__version__._distribution_version`, calls `_resolve_version`, asserts `"unknown"`, and asserts the imported `exasol_adapter.__version__` is unchanged; remove now-unused imports (`os`, `shutil`, `subprocess`, `tempfile`, `Path`, `Optional`)
- [x] R4 In `tests/unit/test_impl.py`, move the two inline comment blocks in `test_version_module_satisfies_dbt_adapter_contract` into its docstring and delete the inline comments, keeping the assertions
- [x] R5 [expert] In `.github/workflows/ci.yml`, remove the ignored `python-version` input from the integration job's `jdx/mise-action@v2` step, add a `uv python install "$PYTHON_VERSION"` step before each install step with `PYTHON_VERSION: ${{ matrix.python_version }}`, and set `UV_PYTHON: ${{ matrix.python_version }}` on each install step without interpolating the version into `run:`
- [x] R6 [expert] In `.github/workflows/ci.yml`, add `FAST_EXASOL_VERSION: "8.29.13"` next to `FAST_PYTHON_VERSION` and, in the pull-request `else` branch of `Generate integration matrix`, filter both `.python_version` and `.exasol_version` with `jq --arg` and `error(...)` unless each filtered list has length 1, passing `FAST_EXASOL_VERSION` through `env` (not a `${{ }}` expansion in `run:`)
- [x] R7 [expert] In `.github/workflows/ci.yml`, set the setup job permissions to `contents: read`, `pull-requests: read`, and `actions: write`, and the checks/integration/report job permissions to `contents: read` and `actions: write`; in `.github/workflows/release.yml`, set the release job permissions to `contents: write` and `actions: read`, keeping workflow-level `permissions: {}`, then run `uv run nox -s workflow:audit`
- [x] R8 [expert] In `.github/workflows/release.yml`, replace the `Verify CI Passed` body to source `HEAD_SHA` from `env: HEAD_SHA: ${{ github.sha }}`, query `repos/$GITHUB_REPOSITORY/actions/runs?head_sha=$HEAD_SHA`, keep only `push`/`pull_request` runs, treat a null conclusion as `pending`, and exit 1 unless the list is non-empty and every conclusion is `success`, printing the commit and conclusions on failure (no `${{ github.sha }}` expansion in `run:`)

## Phase 5: Two-Axis Review Fixes (Standards & Spec)

- [x] R9 Restore `dbt/adapters/exasol/__init__.py` so `dbt.adapters.exasol.__version__` remains an unshadowed submodule (preserving `import dbt.adapters.exasol.__version__` compatibility with `origin/master`), extract `tests/unit/test_version.py` and `tests/unit/test_catalog_and_capabilities.py` with `-> None` type hints, and shrink `tests/unit/test_impl.py` below the 800-line limit
- [x] R10 Add module docstring and helper type hints to `noxfile.py`, add type annotations to `StartDB`/`StopDB` hooks in `noxconfig.py`, expose `fast_python_version` and `fast_exasol_version` on `noxconfig.py::Config`, and include `_ruff`, `_security_lint`, and `audit_workflows` in `noxfile.py::project_check`
- [x] R11 Extract `$/.github/actions/setup-env` composite action to deduplicate CI environment setup and cache keys, derive Fast Matrix defaults from `noxconfig.py` in a single event-resolution step in `.github/workflows/ci.yml`, and expand `dorny/paths-filter` to cover `.github/actions/**`, `.github/workflows/ci.yml`, `mise.toml`, and `uv.lock`
- [x] R12 Update `.github/workflows/release.yml` `Verify CI Passed` to evaluate the latest full-matrix `ci.yml` run (`push`, `workflow_dispatch`, or `schedule`) on `$HEAD_SHA`, await queued/in-progress CI runs via `gh run watch --exit-status`, and cover CI/release workflow scripts with unit tests in `tests/unit/test_workflows.py`

## Phase 6: PR Review Fixes

- [x] R13 In `.github/workflows/release.yml`, restrict `Verify CI Passed` to `push` and `schedule` runs (supersedes the `workflow_dispatch` part of R12), because a dispatch can run a single matrix cell, and cover it in `tests/unit/test_workflows.py`
- [x] R14 In `.github/workflows/ci.yml`, drop `actions: write` from all jobs (supersedes R7): cache and artifact actions authenticate with the runtime token, not `GITHUB_TOKEN`
- [x] R15 Set `cache-mode: none` on the release job, drop the no-op `all-extras` input from `$/.github/actions/setup-env` (the project defines no extras), and correct the stale `version.py` comment in `.gitignore`
