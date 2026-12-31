## MODIFIED Requirements

### Requirement: Continuous Integration

The CI workflow SHALL run automated checks on every pull request and push to the main branch, dynamically deriving runtime matrices from `noxconfig.py` via `nox -s matrix:generate` across Python 3.11, 3.12, 3.13, and 3.14, and failing if any check fails.

#### Scenario: PR triggers CI checks

- **WHEN** a pull request is opened or updated against the main branch
- **THEN** the CI workflow executes `nox -s format:check`, `nox -s lint:code`, `nox -s lint:security`, `nox -s lint:typing`, `nox -s workflow:audit`, `nox -s lint:deprecations`, and `nox -s test:unit -- --coverage` in order
- **AND** when adapter, macro, functional test, Nox, `pyproject.toml`, `uv.lock`, `mise.toml`, or CI workflow/action paths change, the integration test job runs against the Fast Matrix combination derived from `noxconfig.py` (Python 3.14, Exasol 8.29.13)
- **AND** the pull request status reflects pass or fail of all checks

#### Scenario: Push to main triggers CI

- **WHEN** a commit is pushed directly to the main branch
- **THEN** the CI workflow runs all checks across the Full Matrix combinations

#### Scenario: Python matrix derived from noxconfig

- **WHEN** the CI workflow starts
- **THEN** a setup job runs `nox -s matrix:generate -- python_version` to output the Python versions
- **AND** the checks job uses the output as its matrix

### Requirement: Artifact Uploads

The CI workflow SHALL upload coverage (`.coverage`), lint (`.lint.json`), and security (`.security.json`) artifacts for debugging and audit purposes, retaining them for 30 days.

#### Scenario: Coverage report uploaded

- **WHEN** the CI workflow completes unit tests with coverage
- **THEN** the `.coverage`, `.lint.json`, and `.security.json` files are uploaded as artifacts
- **AND** each artifact is associated with the Python version matrix job

#### Scenario: Artifact retention policy

- **WHEN** check artifacts are uploaded
- **THEN** they are automatically deleted after 30 days
- **AND** storage costs are minimized

### Requirement: Tag-Triggered Release

The release workflow SHALL trigger on `vMAJOR.MINOR.PATCH` tags, verify (and await via `gh run watch` if still running) that the latest full-matrix CI workflow run (`push` or `schedule`) on the tagged commit succeeded, build and publish via `uv build` and `uv publish` without shared caches, and create a GitHub Release with generated notes. It SHALL ignore `pull_request` Fast Matrix runs, `workflow_dispatch` runs (whose inputs can reduce the matrix to a single combination), the release run itself, and unrelated workflows.

#### Scenario: Version tag triggers release

- **WHEN** a tag matching pattern `v[0-9]+.[0-9]+.[0-9]+` is pushed and the latest full-matrix CI workflow run (`push` or `schedule`) on that commit succeeded (or completes with `success` while watched)
- **THEN** the package is built without shared CI caches and published to PyPI
- **AND** a GitHub Release is created with the tag name and attached build artifacts

#### Scenario: Superseded cancelled CI run does not block release

- **WHEN** an earlier CI run on the tagged commit was cancelled or failed, and a newer full-matrix run (`push` or `schedule`) of the CI workflow on the same commit succeeded
- **THEN** the release CI verification gate evaluates the latest qualifying CI workflow run and allows the release to proceed

#### Scenario: Manual dispatch does not satisfy the release gate

- **WHEN** the latest full-matrix run (`push` or `schedule`) on the tagged commit failed or does not exist, and a newer `workflow_dispatch` run on the same commit succeeded
- **THEN** the release CI verification gate ignores the `workflow_dispatch` run and blocks the release

#### Scenario: In-progress CI run is awaited before release

- **WHEN** a version tag is pushed while the latest full-matrix CI workflow run on that commit is still queued or in progress
- **THEN** the release CI verification gate waits for that CI workflow run to complete and proceeds only if its final conclusion is `success`

#### Scenario: Non-version tag does not trigger release

- **WHEN** a tag not matching the version pattern is pushed (e.g., `test-tag`)
- **THEN** the release workflow does not run

### Requirement: Local CI Testing

The mise environment SHALL provide tasks (`lint`, `format`, `format-check`, `workflow-audit`, `test`, `test:unit`, `test:integration`, and `check`) that delegate to nox sessions for consistent local and CI behavior.

#### Scenario: Developer runs lint locally

- **WHEN** a developer runs `mise run lint`
- **THEN** `nox -s lint:code lint:security` executes
- **AND** the developer sees the same results as CI

#### Scenario: Developer runs workflow audit locally

- **WHEN** a developer runs `mise run workflow-audit`
- **THEN** `nox -s workflow:audit` audits `.github/workflows` against `.zizmor.yml`

#### Scenario: Developer runs full check locally

- **WHEN** a developer runs `mise run check`
- **THEN** `nox -s format:check lint:code lint:security lint:typing workflow:audit lint:deprecations` executes
- **AND** the developer gets comprehensive feedback before pushing

## ADDED Requirements

### Requirement: Multi-Dimensional Integration Testing

The CI workflow SHALL run integration tests across a multi-dimensional matrix combining Python versions and Exasol database image versions generated via `nox -s matrix:generate -- python_version exasol_version`.

#### Scenario: Integration test runs against specific Exasol DB version

- **WHEN** an integration matrix job runs with `exasol_version=8.29.13`
- **THEN** `nox -s test:integration` receives `--db-version 8.29.13`
- **AND** the pre/post integration test hooks start and stop an Exasol container with image version `8.29.13`
- **AND** functional tests run against that database

### Requirement: Workflow Security Configuration

The repository SHALL maintain a `.zizmor.yml` configuration allowing referential pinning (`ref-pin`) for `actions/*`, `exasol/*`, `astral-sh/*`, `jdx/*`, and `dorny/*`, enforcing SHA hash pinning (`hash-pin`) for all other third-party actions, and passing `nox -s workflow:audit`.

#### Scenario: Valid actions pass security audit

- **WHEN** workflows reference approved actions using version tags matching configured policies
- **THEN** `nox -s workflow:audit` passes with 0 security findings
