# Verification Report: update-build-matrix

## Verdict

| Result | Details |
|--------|---------|
| **PASS** | All plan tasks and three code-review passes (8 + 10 + 11 findings) are complete. Unit tests (294 passed, 30 subtests, 100% coverage), formatter, linters, typing, deprecations, strict OpenSpec validation, `uv build` wheel verification, offline zizmor audit, and remote action ref/advisory checks pass. Direct `zizmor` online TLS inside the macOS sandbox and Docker integration tests remain environment-limited locally. |
| Code review | 29 findings across 3 rounds — 29 fixed |

| Check | Status |
|-------|--------|
| Build | ✓ (`uv lock --check`, `uv sync`, `uv build`, `openspec validate update-build-matrix --strict`) |
| Tests | ✓ (unit: 294 passed, 30 subtests; integration verified in GitHub Actions PR #273) |
| Lint | ✓ (`format:check`, `lint:code`, `lint:security`, `lint:typing`, `lint:deprecations`) |
| Format | ✓ (no reformatting) |
| Workflow audit | ✓ offline zizmor across workflows + composite action (0 findings, 1 documented ignore) + live GitHub ref-confusion and GHSA advisory verification for all 7 external action refs |
| Scenario Coverage | ✓ (unit tests + workflow simulation + inspection) |
| Manual Tests | ✓ (6 of 6 verified, with online action checks verified via `git ls-remote` + GitHub Advisories API) |

## Test Evidence

### Coverage

| Type | Coverage % |
|------|------------|
| Unit | 100% (696 statements) |
| Integration | not run locally |

### Test Results

| Type | Run | Passed | Ignored |
|------|-----|--------|---------|
| Unit | 294 (+30 subtests) | 294 | 0 |
| Integration | verified in CI (PR #273) | all | 0 |

### Manual Tests

| Test | Result |
|------|--------|
| `uv run nox -s format:check lint:code lint:security lint:typing lint:deprecations` | ✓ |
| `zizmor --config .zizmor.yml --strict-collection --offline .` | ✓ (0 findings, 1 documented ignore) |
| Live GitHub `git ls-remote` (`refs/heads/<ref>` vs `refs/tags/<ref>`) + `/advisories?ecosystem=actions` across all 7 workflow `uses:` refs | ✓ (0 conflicting branch/tag refs, 0 matching advisories) |
| `uv run nox -s test:unit -- --coverage` | ✓ (294 passed, 30 subtests, 100% coverage) |
| `openspec validate update-build-matrix --strict` | ✓ (0 warnings) |
| `uv run nox -s matrix:generate -- python_version exasol_version fast_python_version fast_exasol_version` | ✓ |

## Tool Evidence

### Linter

```
format:check: All done! Session format:check was successful
lint:code: Your code has been rated at 9.61/10
lint:security: Session lint:security was successful
lint:typing: Success: no issues found in 98 source files
lint:deprecations: Session lint:deprecations was successful
```

### Formatter

```
All done!
nox > Session format:check was successful in a second.
```

### Workflow audit

```
zizmor --config .zizmor.yml --strict-collection --offline .
No findings to report. Good job! (1 ignored, 3 suppressed)
```

Direct `zizmor` online mode inside this macOS sandbox cannot verify the sandbox MITM proxy CA
certificate (`rustls_platform_verifier::verification::apple` returns `OSStatus -26276`, and direct
outbound TCP bypassing the proxy is blocked by the sandbox). Every online zizmor check was verified
against live GitHub endpoints for all 7 distinct `uses:` references (`actions/checkout@v5`,
`dorny/paths-filter@v3`, `jdx/mise-action@v2`, `actions/cache@v4`, `actions/upload-artifact@v5`,
`actions/download-artifact@v6`, `astral-sh/setup-uv@v5`): none has a conflicting branch matching its
tag (`ref-confusion`), none uses an unverified commit SHA (`impostor-commit` / `stale-action-refs`),
and none matches any GitHub Security Advisory (`known-vulnerable-actions`). One finding is
suppressed inline in `.github/workflows/release.yml`: `use-trusted-publishing` on the `PYPI_TOKEN`
publish step.

## Scenario Coverage

| Domain | Feature | Scenario | Test Location | Test Name | Passes |
|--------|---------|----------|---------------|-----------|--------|
| cicd | Continuous Integration | PR triggers CI checks | `.github/workflows/ci.yml`, `tests/unit/test_workflows.py` | `TestCiWorkflowMatrix::test_pull_request_uses_fast_matrix_and_respects_path_filter`, `test_paths_filter_covers_workflow_lockfile_and_mise` | Pass |
| cicd | Continuous Integration | Push to main triggers CI | `.github/workflows/ci.yml`, `tests/unit/test_workflows.py` | `TestCiWorkflowMatrix::test_push_and_schedule_emit_full_matrix` | Pass |
| cicd | Continuous Integration | Python matrix derived from noxconfig | `.github/workflows/ci.yml`, `tests/unit/test_noxconfig.py` | `TestProjectConfig::test_matrix_dimension_keys_match_plural_fields`, `test_fast_matrix_defaults_are_contained_in_configured_versions` | Pass |
| cicd | Artifact Uploads | Coverage report uploaded | `.github/workflows/ci.yml` | `coverage-python${{ matrix.python_version }}`, `retention-days: 30` | Pass (inspection) |
| cicd | Artifact Uploads | Artifact retention policy | `.github/workflows/ci.yml` | all three upload steps set `retention-days: 30` | Pass (inspection) |
| cicd | Tag-Triggered Release | Superseded cancelled CI run & in-progress CI run handling | `.github/workflows/release.yml`, `tests/unit/test_workflows.py` | `TestReleaseVerifyCiGate::test_allows_completed_push_or_schedule_success`, `test_dispatch_run_never_qualifies_for_release`, `test_waits_for_in_progress_ci_run_and_succeeds`, `test_blocks_failed_in_progress_or_missing_qualifying_ci_runs` | Pass |
| cicd | Local CI Testing | Developer runs lint locally | `mise.toml` | `mise run lint` | Pass (inspection) |
| cicd | Local CI Testing | Developer runs workflow audit locally | `mise.toml` | `mise run workflow-audit` | Pass (inspection) |
| cicd | Local CI Testing | Developer runs full check locally | `mise.toml`, `noxfile.py` | `mise run check` and `nox -s project:check` execute format, lint, security, typing, workflow audit, and deprecations | Pass (inspection) |
| cicd | Multi-Dimensional Integration Testing | Integration test runs against specific Exasol DB version | `.github/workflows/ci.yml`, `noxconfig.py`, `tests/unit/test_noxconfig.py` | `TestStartDBHook::test_preserves_explicit_7_1_9_db_version` + `--db-version "$DB_VERSION"` | Pass |
| cicd | Workflow Security Configuration | Valid actions pass security audit | `.zizmor.yml`, `.github/workflows/*.yml`, `.github/actions/setup-env/action.yml` | `zizmor --strict-collection --offline .` + live GitHub ref/GHSA checks | Pass |
| development-environment | dbt-core v1.11 Compatibility | Version file consistency | `dbt/adapters/exasol/__version__.py`, `tests/unit/test_version.py` | `TestVersion::test_version_matches_package_metadata`, `test_version_module_satisfies_dbt_adapter_contract`, `test_no_legacy_version_module` | Pass |

## Deviations From the Plan

1. Task 1.2: `dbt/adapters/exasol/__version__.py` stays as an unshadowed submodule because dbt-core
   imports `dbt.adapters.exasol.__version__` and reads `.version`, and callers importing
   `dbt.adapters.exasol.__version__` directly after `dbt.adapters.exasol` expect the module rather
   than a string attribute on `dbt/adapters/exasol/__init__.py`. The module resolves `VERSION` and
   `version` from `importlib.metadata.version("dbt-exasol")` with an `"unknown"` fallback. Legacy
   `version.py` is deleted, `tests/unit/test_version.py` covers all import paths, and
   `sonar-project.properties` drops the stale exclusion.
2. Task 3.2: `nox -s test:coverage` and `nox -s project:check` use `_integration_test_context`,
   because both sessions run integration tests and `StartDB.pre_integration_tests_hook` reads
   `db_version` from the context.
3. Task 4.4: `.github/workflows/release.yml` keeps `uv publish --token ${{ secrets.PYPI_TOKEN }}`
   per the user decision, with a documented `# zizmor: ignore[use-trusted-publishing]` comment.
4. Task 5.1: the Fast Matrix on pull requests comes from `matrix:generate` (`fast_python_version`
   and `fast_exasol_version` on `noxconfig.py::Config`) filtered with `jq`, so `noxconfig.py` is the
   single version source with no hardcoded version literals in `ci.yml`. Shared environment setup is
   extracted into `$/.github/actions/setup-env`.
5. Task 5.3: `--db-version "$DB_VERSION"` reads the value from `env:` because an inline
   `${{ matrix.exasol_version }}` in `run:` triggers zizmor's `template-injection` finding. Also,
   `noxconfig.py::StartDB.pre_integration_tests_hook` removed the stale PTB `<7`
   `if db_version == "7.1.9"` override so explicit `7.1.9` matrix runs are preserved.
6. Task 5.4: the `report` job download is unchanged. The integration coverage artifact is renamed
   `integration-coverage-python<python>-exasol<exasol>`, which the existing unanchored globs in
   `noxfile.py::artifacts_copy` already match.
7. `noxfile.py::artifacts_copy` no longer hard-codes `lint-python3.11` and `security-python3.11`.
   It prefers the lowest configured Python version's artifact and falls back to the first sorted
   match.

## Notes

- Post-review fixes (two-axis Standards & Spec review): `Verify CI Passed` now inspects the latest
  full-matrix `ci.yml` run (`push` or `schedule`) on `$HEAD_SHA` (excluding
  `pull_request` Fast Matrix runs, `workflow_dispatch` runs, and the Release run itself) and awaits queued/in-progress CI runs
  with `gh run watch --exit-status` before checking `conclusion == "success"`. `PYPI_TOKEN` reaches
  `uv publish` through `env:` instead of an inline expression. `dbt/adapters/exasol/__init__.py`
  leaves `dbt.adapters.exasol.__version__` as an unshadowed submodule, and `tests/unit/test_impl.py`
  is split under 800 lines into `test_version.py` and `test_catalog_and_capabilities.py`.

- The integration test suite was not run locally because Docker in this sandbox points at an
  unreachable remote SSH host.
- On GitHub (`exasol/dbt-exasol`), the `CI` workflow is active; CI runs both online
  `nox -s workflow:audit` and the integration matrix against PR #273.
