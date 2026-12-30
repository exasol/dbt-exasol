# Verification Report: update-build-matrix

## Verdict

| Result | Details |
|--------|---------|
| **PASS** | All 22 plan tasks and both code-review passes (8 + 10 findings) are complete. Unit tests (285 passed, 100% coverage), formatter, linters, typing, deprecations, strict OpenSpec validation, offline zizmor audit, and remote action ref/advisory checks pass. Direct `zizmor` online TLS inside the macOS sandbox and Docker integration tests remain environment-limited locally. |
| Code review | 18 findings across 2 rounds — 18 fixed |

| Check | Status |
|-------|--------|
| Build | ✓ (`uv lock --check`, `uv sync`, `openspec validate update-build-matrix --strict`) |
| Tests | ✓ (unit: 285 passed, 23 subtests; integration not run locally, see Notes) |
| Lint | ✓ (`format:check`, `lint:code`, `lint:security`, `lint:typing`, `lint:deprecations`) |
| Format | ✓ (no reformatting) |
| Workflow audit | ✓ offline zizmor (0 findings, 1 documented ignore) + live GitHub ref-confusion and GHSA advisory verification for all 7 action refs |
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
| Unit | 285 (+23 subtests) | 285 | 0 |
| Integration | not run locally | - | - |

### Manual Tests

| Test | Result |
|------|--------|
| `uv run nox -s format:check lint:code lint:security lint:typing lint:deprecations` | ✓ |
| `zizmor --config .zizmor.yml --strict-collection --offline .` | ✓ (0 findings, 1 documented ignore) |
| Live GitHub `git ls-remote` (`refs/heads/<ref>` vs `refs/tags/<ref>`) + `/advisories?ecosystem=actions` across all 7 workflow `uses:` refs | ✓ (0 conflicting branch/tag refs, 0 matching advisories) |
| `uv run nox -s test:unit -- --coverage` | ✓ (285 passed, 23 subtests, 100% coverage) |
| `openspec validate update-build-matrix --strict` | ✓ (0 warnings) |
| `uv run nox -s matrix:generate -- python_version exasol_version` | ✓ |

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
| cicd | Continuous Integration | PR triggers CI checks | `.github/workflows/ci.yml` | checks job steps 1 to 7; Fast Matrix filtered to 3.14 x 8.29.13 | Pass (inspection and simulation) |
| cicd | Continuous Integration | Push to main triggers CI | `.github/workflows/ci.yml` | setup job Full Matrix branch on push and schedule | Pass (simulation) |
| cicd | Continuous Integration | Python matrix derived from noxconfig | `.github/workflows/ci.yml`, `tests/unit/test_noxconfig.py` | `TestProjectConfig::test_matrix_dimension_keys_match_plural_fields` + `matrix:generate -- python_version` | Pass |
| cicd | Artifact Uploads | Coverage report uploaded | `.github/workflows/ci.yml` | `coverage-python${{ matrix.python_version }}`, `retention-days: 30` | Pass (inspection) |
| cicd | Artifact Uploads | Artifact retention policy | `.github/workflows/ci.yml` | all three upload steps set `retention-days: 30` | Pass (inspection) |
| cicd | Tag-Triggered Release | Superseded cancelled CI run does not block release | `.github/workflows/release.yml` | `Verify CI Passed` reads the latest `push`-triggered `ci.yml` run on `$HEAD_SHA` via `gh run list` | Pass (simulated `gh run list` cases: success, failure, cancelled, missing, in-progress) |
| cicd | Local CI Testing | Developer runs lint locally | `mise.toml` | `mise run lint` | Pass (inspection) |
| cicd | Local CI Testing | Developer runs workflow audit locally | `mise.toml` | `mise run workflow-audit` | Pass (inspection) |
| cicd | Local CI Testing | Developer runs full check locally | `mise.toml` | `mise run check` executes format, lint, security, typing, workflow audit, and deprecations | Pass (inspection) |
| cicd | Multi-Dimensional Integration Testing | Integration test runs against specific Exasol DB version | `.github/workflows/ci.yml`, `noxconfig.py`, `tests/unit/test_noxconfig.py` | `TestStartDBHook::test_preserves_explicit_7_1_9_db_version` + `--db-version "$DB_VERSION"` | Pass (unit test + simulation) |
| cicd | Workflow Security Configuration | Valid actions pass security audit | `.zizmor.yml`, `.github/workflows/*.yml` | `zizmor --strict-collection --offline .` + live GitHub ref/GHSA checks | Pass |
| development-environment | dbt-core v1.11 Compatibility | Version file consistency | `dbt/adapters/exasol/__version__.py`, `tests/unit/test_impl.py` | `TestVersion::test_version_matches_package_metadata`, `test_version_module_satisfies_dbt_adapter_contract`, `test_no_legacy_version_module` | Pass |

## Deviations From the Plan

1. Task 1.2: `dbt/adapters/exasol/__version__.py` stays because dbt-core imports
   `dbt.adapters.exasol.__version__` and reads `.version`. The module resolves `VERSION` and
   `version` from `importlib.metadata.version("dbt-exasol")` with an `"unknown"` fallback. Legacy
   `version.py` is deleted, `tests/unit/test_impl.py` is updated, `sonar-project.properties` drops
   the stale exclusion, and `specs/development-environment/spec.md` updates the version consistency
   scenario.
2. Task 3.2: `nox -s test:coverage` and `nox -s project:check` use `_integration_test_context`,
   because both sessions run integration tests and `StartDB.pre_integration_tests_hook` reads
   `db_version` from the context.
3. Task 4.4: `.github/workflows/release.yml` keeps `uv publish --token ${{ secrets.PYPI_TOKEN }}`
   per the user decision, with a documented `# zizmor: ignore[use-trusted-publishing]` comment.
4. Task 5.1: the Fast Matrix on pull requests comes from `matrix:generate` filtered with `jq`
   against `FAST_PYTHON_VERSION: "3.14"` and `FAST_EXASOL_VERSION: "8.29.13"`, so the workflow has
   a single version source in `noxconfig.py`.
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

- Post-review fix (findings from the Merge Danger review): `Verify CI Passed` queried every workflow run
  for the tagged SHA, so the in-progress `Release` run counted as `pending` and blocked every release. The
  step now runs `gh run list --workflow ci.yml --event push --commit "$HEAD_SHA" --limit 1` and requires
  `success`. As a consequence the tag must be pushed after CI is green on that commit, and the commit must
  have a `push`-triggered CI run (a tag on a commit never pushed to `master` fails the gate with `missing`).
  `PYPI_TOKEN` now reaches `uv publish` through `env:` instead of an inline expression. The CI workflow is
  currently `disabled_manually` on GitHub, so re-enable it before the next tag; otherwise the gate fails
  with `ci_conclusion=missing`.

- The integration test suite was not run locally because Docker in this sandbox points at an
  unreachable remote SSH host.
- On GitHub (`exasol/dbt-exasol`), the `CI` workflow is currently `disabled_manually` in GitHub
  Actions; re-enabling it will run both online `nox -s workflow:audit` and the integration matrix
  against PR #273.
