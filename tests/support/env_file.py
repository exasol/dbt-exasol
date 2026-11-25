"""Load the repository ``.env`` for the test suite and report shadowed values.

``python-dotenv``'s ``load_dotenv()`` never overrides a variable that is already
present in the process environment, so a value exported by the shell, by ``mise``
or by CI silently wins over the same key in ``.env``. That makes the effective
test configuration differ from the file without saying so — for example a
``DBT_CONN_POOL_SIZE`` in ``.env`` that appears to be in effect but is not.

The exported value stays authoritative (the usual environment-precedence rule);
this module only makes the shadowing visible so the discrepancy cannot go
unnoticed. Values of credentials are redacted: naming the key is what helps, the
secret does not belong in a test log.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from dotenv import (
    dotenv_values,
    load_dotenv,
)

from tests.support.pool_budget import WORKER_INDEX_VAR

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
"""The repository ``.env`` file, independent of the current working directory."""

REDACTED = "<redacted>"
"""Placeholder printed instead of the value of a credential."""

_SENSITIVE_MARKERS = ("PASS", "SECRET", "TOKEN", "KEY", "CREDENTIAL")
"""Fragments that mark an environment variable as a credential."""


def is_sensitive(key: str) -> bool:
    """Return whether *key* names a credential whose value must not be logged."""
    return any(marker in key.upper() for marker in _SENSITIVE_MARKERS)


def shadowed_values(
    file_values: Mapping[str, str | None],
    environment: Mapping[str, str],
) -> dict[str, tuple[str, str]]:
    """Return ``{key: (exported, from_file)}`` for entries the environment shadows.

    Entries without a value in the file, and entries whose file value equals the
    exported value, are not reported: neither changes the effective behaviour.
    """
    return {
        key: (environment[key], value)
        for key, value in file_values.items()
        if value not in (None, "") and key in environment and environment[key] != value
    }


def report_shadowed(
    path: Path | str = ENV_FILE, environment: Mapping[str, str] | None = None
) -> dict[str, tuple[str, str]]:
    """Print a diagnostic for every ``.env`` value the environment shadows."""
    env_path = Path(path)
    env = os.environ if environment is None else environment
    shadowed = shadowed_values(dotenv_values(env_path), env)

    for key, (exported, from_file) in sorted(shadowed.items()):
        shown_exported, shown_file = (REDACTED, REDACTED) if is_sensitive(key) else (repr(exported), repr(from_file))
        print(
            f"⚠ {key}={shown_file} in {env_path.name} is ignored: "
            f"{key}={shown_exported} is already set in the environment"
        )

    return shadowed


def load_env_file(path: Path | str = ENV_FILE, environment: Mapping[str, str] | None = None) -> None:
    """Load *path* into the environment, warning about every value it cannot apply."""
    env_path = Path(path)
    if not env_path.is_file():
        return

    # pytest imports this conftest in the xdist controller and in every worker, and
    # the workers inherit the loaded environment, so report once from the controller.
    env = os.environ if environment is None else environment
    if not env.get(WORKER_INDEX_VAR):
        report_shadowed(env_path, environment)

    load_dotenv(env_path)
