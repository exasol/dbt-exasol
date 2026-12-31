"""Nox sessions for formatting, linting, workflow auditing, testing, and CI reporting."""

from __future__ import annotations

import argparse
import shutil
import warnings
from collections.abc import Mapping
from typing import Any

import nox
from exasol.toolbox.nox._format import (
    _code_format,
    _ruff,
)
from exasol.toolbox.nox._lint import (
    _pylint,
    _security_lint,
    _type_check,
)
from exasol.toolbox.nox._shared import (
    Mode,
    _integration_test_context,
    _unit_test_context,
    get_filtered_python_files,
)
from exasol.toolbox.nox.plugin import NoxTasks

# Suppress FutureWarning about duplicate session registration.
# The toolbox registers default sessions via @nox.session at import time;
# we intentionally override several of them below with project-specific versions.
warnings.filterwarnings("ignore", message=".*has already been registered.*", category=FutureWarning)
from exasol.toolbox.nox._workflow import audit_workflows  # noqa: E402
from exasol.toolbox.nox.tasks import *  # noqa: E402,F403,F401  # pylint: disable=wildcard-import,unused-wildcard-import
from nox import Session  # noqa: E402

from noxconfig import (  # noqa: E402
    DEFAULT_DB_VERSION,
    PROJECT_CONFIG,
    start_test_db,
    stop_test_db,
)

# default actions to be run if nothing is explicitly specified with the -s option
nox.options.sessions = ["format:fix"]


def _create_start_db_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nox -s start:db",
        usage="nox -s start:db -- [-h] [-t | --port {int} --db-version {str} --with-certificate]",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--port", default=8563, type=int, help="forward port for the Exasol DB")
    parser.add_argument(
        "--db-version",
        default=DEFAULT_DB_VERSION,
        type=str,
        help="Exasol DB version to be used",
    )
    parser.add_argument(
        "--with-certificate",
        default=False,
        action="store_true",
        help="Add a certificate to the Exasol DB",
    )
    return parser


@nox.session(name="db:start", python=False)
def start_db(session: Session) -> None:
    """Start a test database"""
    parser = _create_start_db_parser()
    args = parser.parse_args(session.posargs)
    start_test_db(
        session=session,
        port=args.port,
        db_version=args.db_version,
        with_certificate=args.with_certificate,
    )


@nox.session(name="db:stop", python=False)
def stop_db(session: Session) -> None:
    """Stop the test database"""
    stop_test_db(session=session)


@nox.session(name="artifacts:copy", python=False)  # type: ignore[no-redef]
def artifacts_copy(session: Session) -> None:
    """
    Copy artifacts from CI jobs and generate coverage XML for SonarQube.

    Usage:
        nox -s artifacts:copy -- <artifacts_dir>
    """
    # Parse artifacts directory argument
    artifacts_dir = session.posargs[0] if session.posargs else "artifacts"
    artifacts_path = PROJECT_CONFIG.root_path / artifacts_dir

    # Find all coverage files from all Python versions (unit and integration tests)
    unit_coverage = list(artifacts_path.glob("coverage-python*/.coverage"))
    integration_coverage = list(artifacts_path.glob("integration-coverage-python*/.coverage"))
    coverage_files = unit_coverage + integration_coverage

    if not coverage_files:
        session.error(f"No coverage files found in {artifacts_path}")

    session.log(f"Found {len(coverage_files)} coverage file(s)")

    # Combine all coverage files from all Python versions
    session.run(
        "coverage",
        "combine",
        "--keep",
        f"--rcfile={PROJECT_CONFIG.root_path / 'pyproject.toml'}",
        *[str(f) for f in coverage_files],
    )

    # Copy lint and security artifacts from the first Python version in the
    # matrix (they're identical across versions). Prefer the artifact of the
    # first configured Python version; a manual dispatch that ran a single
    # other Python version only uploads that one, so fall back to it instead
    # of silently skipping the Sonar lint/security reports.
    first_python_version = PROJECT_CONFIG.python_versions[0]
    for prefix, file_name in (("lint", ".lint.json"), ("security", ".security.json")):
        preferred = artifacts_path / f"{prefix}-python{first_python_version}" / file_name
        candidates = sorted(artifacts_path.glob(f"{prefix}-python*/{file_name}"))
        source = preferred if preferred.exists() else (candidates[0] if candidates else None)
        if source is None:
            session.log(f"No {file_name} found in {artifacts_path}")
            continue
        session.log(f"Copying {source}")
        shutil.copy(str(source), str(PROJECT_CONFIG.root_path / file_name))

    # Generate coverage report (enforce threshold after combining all jobs)
    session.run(
        "coverage",
        "report",
        "-m",
        "--fail-under=85",
        f"--rcfile={PROJECT_CONFIG.root_path / 'pyproject.toml'}",
    )

    # Generate XML coverage report for SonarQube
    session.run(
        "coverage",
        "xml",
        "-o",
        "ci-coverage.xml",
        f"--rcfile={PROJECT_CONFIG.root_path / 'pyproject.toml'}",
    )


@nox.session(name="sonar:check", python=False)  # type: ignore[no-redef]
def sonar_check(session: Session) -> None:
    """
    Upload artifacts to sonar for analysis.

    Usage:
        nox -s sonar:check
    """
    import os

    sonar_token = os.getenv("SONAR_TOKEN")
    if not sonar_token:
        session.error("SONAR_TOKEN environment variable is not set")

    # Build pysonar command
    # Note: Most settings are in sonar-project.properties file
    command = [
        "pysonar",
        "--sonar-token",
        sonar_token,
    ]

    session.log("Running pysonar")
    session.run(*command)


# Override test sessions to use project-specific test paths
# (tests/unit and tests/functional instead of test/unit and test/integration)


def _run_unit_tests(session: Session, context: Mapping[str, Any]) -> None:
    """Helper to run unit tests with the correct path."""
    test_path = PROJECT_CONFIG.root_path / "tests" / "unit"
    if context["coverage"]:
        command = [
            "pytest",
            "-v",
            "--cov=dbt",
            "--cov-append",
            f"--cov-config={PROJECT_CONFIG.root_path / 'pyproject.toml'}",
            str(test_path),
        ] + context["fwd-args"]
    else:
        command = ["pytest", "-v", str(test_path)] + context["fwd-args"]
    session.run(*command)


def _run_integration_tests(session: Session, context: Mapping[str, Any]) -> None:
    """Helper to run integration/functional tests with the correct path."""
    pm = NoxTasks.plugin_manager(PROJECT_CONFIG)
    pm.hook.pre_integration_tests_hook(session=session, config=PROJECT_CONFIG, context=context)
    test_path = PROJECT_CONFIG.root_path / "tests" / "functional"

    # Check if -n flag is already in fwd-args, if not add -n 8 for parallel execution
    has_n_flag = any(arg.startswith("-n") or arg.startswith("--numprocesses") for arg in context["fwd-args"])
    parallel_args = [] if has_n_flag else ["-n8"]

    if context["coverage"]:
        command = (
            [
                "pytest",
                "-v",
                "--cov=dbt",
                "--cov-append",
                f"--cov-config={PROJECT_CONFIG.root_path / 'pyproject.toml'}",
            ]
            + parallel_args
            + [str(test_path)]
            + context["fwd-args"]
        )
    else:
        command = ["pytest", "-v"] + parallel_args + [str(test_path)] + context["fwd-args"]
    session.run(*command)
    pm.hook.post_integration_tests_hook(session=session, config=PROJECT_CONFIG, context=context)


@nox.session(name="test:unit", python=False)  # type: ignore[no-redef]
def unit_tests(session: Session) -> None:
    """Runs all unit tests"""
    context = _unit_test_context(session)
    _run_unit_tests(session, context)


@nox.session(name="test:integration", python=False)  # type: ignore[no-redef]
def integration_tests(session: Session) -> None:
    """Runs all integration/functional tests"""
    context = _integration_test_context(session)
    _run_integration_tests(session, context)


@nox.session(name="test:coverage", python=False)  # type: ignore[no-redef]
def coverage(session: Session) -> None:
    """Runs all tests (unit + integration) and reports the code coverage"""
    context = _integration_test_context(session, coverage=True)
    coverage_file = PROJECT_CONFIG.root_path / ".coverage"
    coverage_file.unlink(missing_ok=True)
    _run_unit_tests(session, context)
    _run_integration_tests(session, context)
    session.run("coverage", "report", "-m", "--fail-under=85")


@nox.session(name="test:coverage-unit", python=False)  # type: ignore[no-redef]
def coverage_unit(session: Session) -> None:
    """Runs unit tests and reports code coverage with 85% threshold"""
    context = _unit_test_context(session, coverage=True)
    coverage_file = PROJECT_CONFIG.root_path / ".coverage"
    coverage_file.unlink(missing_ok=True)
    _run_unit_tests(session, context)
    session.run("coverage", "report", "-m", "--fail-under=85")


@nox.session(name="test:coverage-integration", python=False)  # type: ignore[no-redef]
def coverage_integration(session: Session) -> None:
    """Runs integration tests and reports code coverage with 85% threshold"""
    context = _integration_test_context(session, coverage=True)
    coverage_file = PROJECT_CONFIG.root_path / ".coverage"
    coverage_file.unlink(missing_ok=True)
    _run_integration_tests(session, context)
    session.run("coverage", "report", "-m", "--fail-under=85")


@nox.session(name="lint:deprecations", python=False)  # type: ignore[no-redef]
def lint_deprecations(session: Session) -> None:
    """Fail on any dbt-core deprecation triggered by adapter-owned macros/fixtures.

    Runs `dbt parse` against the adapter-owned fixture project under
    tests/fixtures/deprecation_audit/ with `warn-error: true`, so any
    `dbt.deprecations.*Deprecation` event (e.g. MissingPlusPrefixDeprecation,
    CustomKeyInConfigDeprecation) becomes a hard error. `dbt parse` is offline and
    does not require a live database connection.
    """
    fixture_dir = PROJECT_CONFIG.root_path / "tests" / "fixtures" / "deprecation_audit"
    env = {
        "DBT_WARN_ERROR": "true",
        "DBT_PROFILES_DIR": str(fixture_dir),
    }
    session.run(
        "dbt",
        "parse",
        "--project-dir",
        str(fixture_dir),
        "--profiles-dir",
        str(fixture_dir),
        env=env,
        external=True,
    )


@nox.session(name="project:check", python=False)  # type: ignore[no-redef]
def project_check(session: Session) -> None:
    """Runs all available checks on the project"""
    context = _integration_test_context(session, coverage=True)
    py_files = get_filtered_python_files(PROJECT_CONFIG.root_path)
    source_files = get_filtered_python_files(PROJECT_CONFIG.source_code_path)
    coverage_file = PROJECT_CONFIG.root_path / ".coverage"
    coverage_file.unlink(missing_ok=True)
    _ruff(session, mode=Mode.Check, files=py_files)
    _code_format(session, Mode.Check, py_files)
    _pylint(session, py_files)
    _security_lint(session, source_files)
    _type_check(session, py_files)
    audit_workflows(session)
    lint_deprecations(session)
    _run_unit_tests(session, context)
    _run_integration_tests(session, context)
    session.run("coverage", "report", "-m", "--fail-under=85")
