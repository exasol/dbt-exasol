"""Nox project configuration and Exasol test database lifecycle hooks."""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from exasol.toolbox.config import BaseConfig
from exasol.toolbox.nox.plugin import hookimpl
from nox import Session
from pydantic import (
    computed_field,
)

DEFAULT_PORT = 8563
DEFAULT_DB_VERSION = "8.29.13"
CONTAINER_SUFFIX = "test"
CONTAINER_NAME = f"db_container_{CONTAINER_SUFFIX}"


def start_test_db(
    session: Session,
    port: int = DEFAULT_PORT,
    db_version: str = DEFAULT_DB_VERSION,
    with_certificate: bool = False,
) -> None:
    # For Docker in a VM setup, refer to the ``doc/user_guide/developer_guide.rst``
    command = [
        "itde",
        "spawn-test-environment",
        "--environment-name",
        CONTAINER_SUFFIX,
        "--database-port-forward",
        f"{port}",
        "--bucketfs-port-forward",
        "2580",
        "--docker-db-image-version",
        db_version,
        "--db-mem-size",
        os.getenv("EXASOL_DB_MEM_SIZE", "16GB"),
    ]
    if with_certificate:
        command.append(
            "--create-certificates",
        )

    session.run(
        *command,
        external=True,
        env={"PYTHONWARNINGS": "ignore:::requests"},
    )

    # Note: Test role setup is now handled by pytest fixture in tests/conftest.py
    # This ensures it runs for both nox and pure pytest calls


def stop_test_db(session: Session) -> None:
    session.run("docker", "kill", CONTAINER_NAME, external=True)


class StartDB:
    """Nox plugin hook starting the Exasol container before integration tests."""

    @hookimpl
    def pre_integration_tests_hook(
        self,
        session: Session,
        config: BaseConfig,
        context: Mapping[str, Any],
    ) -> None:
        port = context.get("port", DEFAULT_PORT)
        db_version = context.get("db_version") or DEFAULT_DB_VERSION
        start_test_db(session=session, port=port, db_version=db_version)


class StopDB:
    """Nox plugin hook stopping the Exasol container after integration tests."""

    @hookimpl
    def post_integration_tests_hook(
        self,
        session: Session,
        config: BaseConfig,
        context: Mapping[str, Any],
    ) -> None:
        stop_test_db(session=session)


class Config(BaseConfig):
    """Project configuration extending exasol-toolbox BaseConfig."""

    @computed_field  # type: ignore[misc]
    @property
    def source_code_path(self) -> Path:
        """
        Path to the source code of the project.

        Override to use dbt/ directory instead of project_name.
        The project name is dbt-exasol, but source code is in dbt/.
        """
        return self.root_path / "dbt"

    @computed_field  # type: ignore[misc]
    @property
    def has_documentation(self) -> bool:
        """
        This repository does not build Sphinx documentation from source.

        The documentation is maintained and published outside of this repository,
        so the PTB's documentation sessions and generated workflow templates do
        not apply here.
        """
        return False

    @computed_field  # type: ignore[misc]
    @property
    def python_version(self) -> tuple[str, ...]:
        """
        Matrix dimension key serialized by ``nox -s matrix:generate``.

        Exposes ``python_versions`` under the singular JSON key
        ``python_version`` expected by GitHub Actions matrix expressions.
        """
        return self.python_versions

    @computed_field  # type: ignore[misc]
    @property
    def exasol_version(self) -> tuple[str, ...]:
        """
        Matrix dimension key serialized by ``nox -s matrix:generate``.

        Exposes ``exasol_versions`` under the singular JSON key
        ``exasol_version`` expected by GitHub Actions matrix expressions.
        """
        return self.exasol_versions

    @computed_field  # type: ignore[misc]
    @property
    def fast_python_version(self) -> str:
        """
        Default Python version for the Fast Matrix on pull requests.

        Selects the newest configured Python version so ``noxconfig.py``
        remains the single source of truth for CI version selection.
        """
        return self.python_versions[-1]

    @computed_field  # type: ignore[misc]
    @property
    def fast_exasol_version(self) -> str:
        """
        Default Exasol database version for the Fast Matrix on pull requests.

        Exposes ``DEFAULT_DB_VERSION`` so ``noxconfig.py`` remains the single
        source of truth for CI version selection.
        """
        return DEFAULT_DB_VERSION


PROJECT_CONFIG = Config(
    root_path=Path(__file__).parent,
    project_name="dbt-exasol",
    plugins_for_nox_sessions=(StartDB, StopDB),
    python_versions=("3.11", "3.12", "3.13", "3.14"),
    # Changes for 7.x and 2025.1.x have not yet been made. 7.x works for all tests,
    # except for the examples/UDFs. These will be resolved in:
    # https://github.com/exasol/pyexasol/issues/273
    exasol_versions=("8.29.13",),
)
