## Why

The dbt-exasol project relies on `exasol-toolbox` (PTB) for standardized Nox sessions and matrix orchestration, but the dependency was previously pinned to `<7` due to legacy version file incompatibilities (`version.py` and `_version` removal). Furthermore, PTB 11 has removed the legacy `matrix:python` Nox session, replacing it with the dynamic `matrix:generate` task, and introduced `zizmor` workflow security scanning (`workflow:audit`). We need to upgrade to PTB 11.0 to support flexible multi-dimensional build matrices (Python versions × Exasol DB versions) in CI/CD, adopt modern version resolution via `importlib.metadata`, and establish automated workflow security auditing.

## What Changes

- **Upgrade PTB**: Upgrade `exasol-toolbox` dependency from `>=5.1.0,<7` to `>=11.0.0,<12` in `pyproject.toml` and re-lock dependencies.
- **Dynamic Build Matrix**: Replace deprecated `nox -s matrix:python` in CI with PTB 11's `nox -s matrix:generate -- <keys>`.
- **Multi-Dimensional Testing**: Add `@computed_field` aliases (`python_version`, `exasol_version`) to `Config` in `noxconfig.py` to drive Cartesian product testing across Python and Exasol versions in CI integration tests.
- **Fast Matrix**: Structure CI to run a single Python 3.14 + Exasol 8.29.13 combination on pull requests for fast developer feedback, while executing the Full Matrix across all configured dimensions on pushes and nightly schedules.
- **Package Versioning Migration**: **BREAKING (internal)**: Remove `dbt/adapters/exasol/version.py`, resolve `__version__` via `importlib.metadata` in `dbt/adapters/exasol/__version__.py` and `dbt/adapters/exasol/__init__.py` (preserving dbt-core's `dbt.adapters.exasol.__version__.version` contract), and remove `version_filepath` and `_version` checks.
- **Internal Nox API Migration**: Update `noxfile.py` to use PTB 10/11 context functions (`_unit_test_context`, `_integration_test_context`), and remove `.lint.txt` references (superseded by `.lint.json`).
- **Workflow Security Audit (Zizmor)**: Add `.zizmor.yml` configuration and integrate `nox -s workflow:audit` into the CI checks pipeline and local check suites.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `cicd`: Update CI requirements to use `nox -s matrix:generate`, support multi-dimensional matrix combinations (Python × Exasol DB), run `workflow:audit` (zizmor), remove `.lint.txt` from artifacts, verify the latest `push`-triggered CI workflow run before tag release, and support Fast Matrix execution on pull requests alongside Full Matrix execution on pushes and schedules.
- `development-environment`: Update version consistency requirements after removing legacy `dbt/adapters/exasol/version.py` and `nox -s version:check` in favor of `importlib.metadata`.

## Impact

- `pyproject.toml` & `uv.lock`: Dependency bump for `exasol-toolbox>=11.0.0,<12`, removal of `version.py` from coverage omissions, and updated lockfile.
- `dbt/adapters/exasol/version.py`: Removed.
- `dbt/adapters/exasol/__version__.py` & `dbt/adapters/exasol/__init__.py`: Resolve `VERSION`, `version`, and `__version__` from `importlib.metadata` with `"unknown"` fallback when uninstalled.
- `sonar-project.properties`: Removed stale `dbt/adapters/exasol/version.py` coverage exclusion.
- `noxconfig.py`: Added `python_version`, `exasol_version`, and `has_documentation=False`; removed `version_filepath` and the stale PTB `<7` `db_version == "7.1.9"` override.
- `noxfile.py`: Migrated context helpers to `_unit_test_context` and `_integration_test_context`; removed `_version` and `.lint.txt`; generalized lint/security artifact lookup across Python versions.
- `.zizmor.yml`: Created with action pinning policies.
- `.github/workflows/ci.yml`: Updated setup matrix generation, checks, integration parameters, least-privilege permissions, and zizmor audit.
- `.github/workflows/release.yml`: Hardened permissions, disabled shared caches, read the latest `push`-triggered CI workflow run on the tagged commit, passed the `PYPI_TOKEN` through `env:` on the publish step, and documented the `use-trusted-publishing` zizmor ignore.
- `mise.toml` & `AGENTS.md`: Added `workflow-audit` task and included `workflow:audit` in `check`.
- `tests/unit/test_impl.py` & `tests/unit/test_noxconfig.py`: Added unit tests for package metadata versioning and `noxconfig` hooks/matrix keys.
- `CONTEXT.md`, `docs/adr/0001-hybrid-uv-ptb11-build-matrix.md`, & `.gitignore`: Added build-matrix domain glossary, ADR-0001, and `.pi/` local state ignore.
