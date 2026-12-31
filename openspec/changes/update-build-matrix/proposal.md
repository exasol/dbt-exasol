## Why

The dbt-exasol project relies on `exasol-toolbox` (PTB) for standardized Nox sessions and matrix orchestration, but the dependency was previously pinned to `<7` due to legacy version file incompatibilities (`version.py` and `_version` removal). Furthermore, PTB 11 has removed the legacy `matrix:python` Nox session, replacing it with the dynamic `matrix:generate` task, and introduced `zizmor` workflow security scanning (`workflow:audit`). We need to upgrade to PTB 11.0 to support flexible multi-dimensional build matrices (Python versions × Exasol DB versions) in CI/CD, adopt modern version resolution via `importlib.metadata`, and establish automated workflow security auditing.

## What Changes

- **Upgrade PTB**: Upgrade `exasol-toolbox` dependency from `>=5.1.0,<7` to `>=11.0.0,<12` in `pyproject.toml` and re-lock dependencies.
- **Dynamic Build Matrix**: Replace deprecated `nox -s matrix:python` in CI with PTB 11's `nox -s matrix:generate -- <keys>`.
- **Multi-Dimensional Testing**: Add `@computed_field` properties (`python_version`, `exasol_version`, `fast_python_version`, `fast_exasol_version`) to `Config` in `noxconfig.py` to drive Cartesian product testing and Fast Matrix defaults from a single configuration source.
- **Fast Matrix**: Structure CI to run a single Python 3.14 + Exasol 8.29.13 combination on pull requests affecting adapter, test, dependency, or CI paths for fast developer feedback, while executing the Full Matrix across all configured dimensions on pushes, manual dispatches, and nightly schedules.
- **Shared CI Environment Setup**: Extract `$/.github/actions/setup-env` composite action to centralize mise, cache keys, Python installation, and `uv` dependency synchronization across CI jobs.
- **Package Versioning Migration**: **BREAKING (internal)**: Remove `dbt/adapters/exasol/version.py`, resolve `VERSION` and `version` via `importlib.metadata` in `dbt/adapters/exasol/__version__.py` while keeping `dbt.adapters.exasol.__version__` as an unshadowed submodule (preserving `dbt-core` and `origin/master` import compatibility), and remove `version_filepath` and `_version` checks.
- **Internal Nox API Migration**: Update `noxfile.py` to use PTB 10/11 context functions (`_unit_test_context`, `_integration_test_context`), include `ruff`, `bandit`, and `workflow:audit` in `project:check`, and remove `.lint.txt` references (superseded by `.lint.json`).
- **Workflow Security Audit & Release Hardening (Zizmor)**: Add `.zizmor.yml` configuration, integrate `nox -s workflow:audit` into CI and local check suites, harden workflow token permissions and expression handling, and update `.github/workflows/release.yml` to verify (and await if in progress) the latest full-matrix `ci.yml` run (`push`, `workflow_dispatch`, or `schedule`) on the tagged commit.
- **Build Context & Architecture Documentation**: Record `CONTEXT.md`, ADR-0001 (`docs/adr/0001-hybrid-uv-ptb11-build-matrix.md`), and `.pi/` ignore entry.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `cicd`: Update CI requirements to use `nox -s matrix:generate`, support multi-dimensional matrix combinations (Python × Exasol DB), centralize setup via `$/.github/actions/setup-env`, run `workflow:audit` (zizmor), remove `.lint.txt` from artifacts, verify and await the latest full-matrix CI workflow run (`push`, `workflow_dispatch`, or `schedule`) before tag release, and support path-filtered Fast Matrix execution on pull requests alongside Full Matrix execution on pushes, dispatches, and schedules.
- `development-environment`: Update version consistency requirements after removing legacy `dbt/adapters/exasol/version.py` and `nox -s version:check` in favor of `importlib.metadata`.

## Impact

- `pyproject.toml` & `uv.lock`: Dependency bump for `exasol-toolbox>=11.0.0,<12`, removal of `version.py` from coverage omissions, and updated lockfile.
- `dbt/adapters/exasol/version.py`: Removed.
- `dbt/adapters/exasol/__version__.py` & `dbt/adapters/exasol/__init__.py`: Resolve `VERSION` and `version` from `importlib.metadata` with `"unknown"` fallback when uninstalled, keeping `dbt.adapters.exasol.__version__` as an unshadowed submodule.
- `sonar-project.properties`: Removed stale `dbt/adapters/exasol/version.py` coverage exclusion.
- `noxconfig.py`: Added `python_version`, `exasol_version`, `fast_python_version`, `fast_exasol_version`, and `has_documentation=False`; typed database hooks; removed `version_filepath` and the stale PTB `<7` `db_version == "7.1.9"` override.
- `noxfile.py`: Added module docstring and helper type hints; migrated context helpers to `_unit_test_context` and `_integration_test_context`; added `_ruff`, `_security_lint`, and `audit_workflows` to `project:check`; removed `_version` and `.lint.txt`; generalized lint/security artifact lookup across Python versions.
- `.zizmor.yml`: Created with action pinning policies.
- `.github/actions/setup-env/action.yml` & `.github/workflows/ci.yml`: Extracted shared environment setup composite action, updated matrix generation to derive Fast Matrix defaults from `noxconfig.py`, expanded integration path filters (`.github/actions/**`, `.github/workflows/ci.yml`, `mise.toml`, `uv.lock`), added least-privilege permissions, and wired zizmor audit.
- `.github/workflows/release.yml`: Hardened permissions, disabled shared caches, awaited and verified the latest full-matrix CI workflow run (`push`, `workflow_dispatch`, or `schedule`) on the tagged commit, passed `PYPI_TOKEN` through `env:` on the publish step, and documented the `use-trusted-publishing` zizmor ignore.
- `mise.toml` & `AGENTS.md`: Added `workflow-audit` task and included `workflow:audit` in `check`.
- `tests/unit/test_version.py`, `tests/unit/test_catalog_and_capabilities.py`, `tests/unit/test_noxconfig.py`, `tests/unit/test_workflows.py`, & `tests/unit/test_impl.py`: Split adapter unit test suites under 800 lines and added unit coverage for package metadata versioning, `noxconfig` hooks/matrix keys, and CI/release workflow scripts.
- `CONTEXT.md`, `docs/adr/0001-hybrid-uv-ptb11-build-matrix.md`, & `.gitignore`: Added build-matrix domain glossary, ADR-0001, and `.pi/` local state ignore.
