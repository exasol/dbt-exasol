# Verification Report: update-build-matrix

## Verdict

| Result | Details |
|--------|---------|
| **PASS** | All 22 tasks are complete. Unit tests, formatter, linters, typing, and the offline workflow audit pass. Two checks are environment-limited and cannot be completed in this sandbox: the online zizmor audits and the integration test suite. |
| Code review | 8 findings — 8 fixed |

| Check | Status |
|-------|--------|
| Build | ✓ (`uv lock`, `uv sync`, `openspec validate`) |
| Tests | ✓ (unit: 282 passed; integration not run, see Notes) |
| Lint | ✓ (`format:check`, `lint:code`, `lint:security`, `lint:typing`, `lint:deprecations`) |
| Format | ✓ (no reformatting) |
| Workflow audit | ✓ offline (0 findings, 1 documented ignore); online audits blocked by sandbox TLS |
| Scenario Coverage | ✓ (by workflow inspection and local simulation; no automated test suite exists for CI YAML) |
| Manual Tests | ✓ (5 of 6 commands, see Manual Tests) |

## Test Evidence

### Coverage

| Type | Coverage % |
|------|------------|
| Unit | 100% (696 statements) |
| Integration | not run |

### Test Results

| Type | Run | Passed | Ignored |
|------|-----|--------|---------|
| Unit | 282 (+20 subtests) | 282 | 0 |
| Integration | not run | - | - |

### Manual Tests

| Test | Result |
|------|--------|
| `uv run nox -s format:check lint:code lint:security lint:typing` | ✓ |
| `uv run nox -s lint:deprecations` | ✓ |
| `uv run nox -s workflow:audit` (offline) | ✓ |
| `uv run nox -s test:unit -- --coverage` | ✓ |
| `openspec validate update-build-matrix` | ✓ (2 warnings on requirement length) |
| `uv run nox -s matrix:generate -- python_version exasol_version` | ✓ |

## Tool Evidence

### Linter

```
format:check: All done! Session format:check was successful
lint:code: Your code has been rated at 9.61/10
lint:security: Session lint:security was successful
lint:typing: Success: no issues found in 97 source files
lint:deprecations: Session lint:deprecations was successful
```

### Formatter

```
All done!
nox > Session format:check was successful in a second.
```

### Workflow audit

```
zizmor --config .zizmor.yml --offline .
No findings to report. Good job! (1 ignored, 3 suppressed)
```

The online audit (`nox -s workflow:audit` without `--offline`) fails in this sandbox before
reporting findings: zizmor's TLS stack cannot verify the sandbox proxy certificate
(`OSStatus -26276`) while fetching refs for `actions/checkout`. One finding is suppressed inline
in `.github/workflows/release.yml`: `use-trusted-publishing` on the PyPI token publish step.

## Scenario Coverage

| Domain | Feature | Scenario | Test Location | Test Name | Passes |
|--------|---------|----------|---------------|-----------|--------|
| cicd | Continuous Integration | PR triggers CI checks | `.github/workflows/ci.yml` | checks job steps 1 to 7; integration matrix filtered to 3.14 x 8.29.13 | Pass (inspection and simulation) |
| cicd | Continuous Integration | Push to main triggers CI | `.github/workflows/ci.yml` | setup job full-matrix branch on push and schedule | Pass (simulation) |
| cicd | Continuous Integration | Python matrix derived from noxconfig | `.github/workflows/ci.yml` | setup job `matrix:generate -- python_version` | Pass (command run) |
| cicd | Artifact Uploads | Coverage report uploaded | `.github/workflows/ci.yml` | `coverage-python${{ matrix.python_version }}`, `retention-days: 30` | Pass (inspection) |
| cicd | Artifact Uploads | Artifact retention policy | `.github/workflows/ci.yml` | all three upload steps set `retention-days: 30` | Pass (inspection) |
| cicd | Local CI Testing | Developer runs lint locally | `mise.toml` | `mise run lint` | Pass (inspection) |
| cicd | Local CI Testing | Developer runs full check locally | `mise.toml` | `mise run check` includes `workflow:audit` | Pass (inspection) |
| cicd | Multi-Dimensional Integration Testing | Integration test runs against specific Exasol DB version | `.github/workflows/ci.yml`, `noxfile.py` | integration job forwards `--db-version "$DB_VERSION"`; `_integration_test_context` yields `db_version` | Pass (simulation); no database run |
| cicd | Workflow Security Configuration | Valid actions pass security audit | `.zizmor.yml`, `.github/workflows/*.yml` | `zizmor --offline .` | Pass |

## Deviations From the Plan

1. Task 1.2: `dbt/adapters/exasol/__version__.py` stays. dbt-core imports
   `dbt.adapters.exasol.__version__` and reads `.version`, so the module gets its value from
   `importlib.metadata.version("dbt-exasol")` instead of a literal. The legacy `version.py` is
   deleted, `tests/unit/test_impl.py` drops the `version.py` sync test, and
   `sonar-project.properties` drops the stale exclusion.
2. Task 3.2: `nox -s test:coverage` and `nox -s project:check` use `_integration_test_context`,
   because both sessions run integration tests and `StartDB.pre_integration_tests_hook` reads
   `db_version` from the context.
3. Task 4.4: `.github/workflows/release.yml` keeps `uv publish --token ${{ secrets.PYPI_TOKEN }}`
   per the user decision. The step carries a documented
   `# zizmor: ignore[use-trusted-publishing]` comment.
4. Task 5.1: the PR fast matrix comes from `matrix:generate` filtered with `jq` against two
   workflow-level constants, `FAST_PYTHON_VERSION: "3.14"` and `FAST_EXASOL_VERSION: "8.29.13"`,
   so the workflow has one version source. If `noxconfig.py` drops 3.14, PR setup fails loudly.
5. Task 5.3: `--db-version "$DB_VERSION"` reads the value from `env:` because an inline
   `${{ matrix.exasol_version }}` in `run:` triggers zizmor's `template-injection` finding.
6. Task 5.4: the `report` job download is unchanged. The integration coverage artifact is renamed
   `integration-coverage-python<python>-exasol<exasol>`, which the existing unanchored globs in
   `noxfile.py::artifacts_copy` already match.
7. `noxfile.py::artifacts_copy` no longer hard-codes `lint-python3.11` and `security-python3.11`.
   It prefers the lowest configured Python version's artifact and falls back to the first sorted
   match.

## Notes

- The integration test suite was not run. Docker in this sandbox points at a remote SSH host that
  the sandbox cannot reach, so `itde spawn-test-environment` cannot start an Exasol container.
  The changed code paths are covered by the unit suite, and the CI matrix changes are verified by
  inspection and local simulation only.
- The online zizmor audits (`impostor-commit`, `ref-confusion`, `stale-action-refs`,
  `known-vulnerable-actions`) did not run because of the sandbox TLS restriction. Run
  `nox -s workflow:audit` on a developer machine or in CI before merging.
- `openspec validate` reports two warnings about requirement text longer than 500 characters in
  `specs/cicd/spec.md`. They do not block validation.
- The workflow YAML changes have not run on a GitHub runner. Matrix expansion, artifact download,
  and Sonar coverage reporting were checked structurally and by simulating the `run:` blocks
  locally.
- The pre-existing condition in `should-run-integration` still lets a manual dispatch on any
  branch run integration tests. It is outside this change.
