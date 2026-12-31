## MODIFIED Requirements

### Requirement: dbt-core v1.11 Compatibility

The development environment SHALL support dbt-core v1.11+ and dbt-adapters v1.11+ while resolving adapter package version metadata from `pyproject.toml`.

#### Scenario: Dependency versions updated

- **GIVEN** a `pyproject.toml` with dependency constraints
- **WHEN** the adapter is installed
- **THEN** it requires compatible `dbt-core` and `dbt-adapters` versions

#### Scenario: Test dependencies updated

- **GIVEN** dev dependencies in `pyproject.toml`
- **WHEN** running the test suite
- **THEN** `dbt-tests-adapter` is available

#### Scenario: Version file consistency

- **GIVEN** `pyproject.toml` declares the package version
- **WHEN** `dbt.adapters.exasol` or `dbt.adapters.exasol.__version__` is imported from an installed environment
- **THEN** `dbt.adapters.exasol.__version__` remains an unshadowed submodule whose `version` and `VERSION` attributes resolve the `pyproject.toml` version via `importlib.metadata`
- **AND** no legacy `dbt/adapters/exasol/version.py` file exists

#### Scenario: Behavior change flags compatibility

- **GIVEN** a `dbt_project.yml` with v1.11 behavior flags (`require_unique_project_resource_names`, `require_ref_searches_node_package_before_root`)
- **WHEN** running dbt commands
- **THEN** the adapter does not error

#### Scenario: Deprecation warnings handling

- **GIVEN** existing dbt projects with YAML configurations
- **WHEN** running `dbt parse` or `dbt compile`
- **THEN** deprecation warnings from dbt-core do not break existing functionality
