"""dbt-exasol adapter version.

dbt-core imports this module dynamically and reads its ``version`` attribute
(``dbt.adapters.factory``, ``dbt.adapters.base.impl`` and ``dbt.version``), so
the module must keep this exact name. The value is resolved from the installed
package metadata, which keeps ``pyproject.toml`` as the single source of truth
instead of duplicating the version as a literal.
"""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _distribution_version

DISTRIBUTION_NAME = "dbt-exasol"
UNKNOWN_VERSION = "unknown"


def _resolve_version() -> str:
    try:
        return _distribution_version(DISTRIBUTION_NAME)
    except PackageNotFoundError:
        # Running from a source checkout without an (editable) install.
        return UNKNOWN_VERSION


VERSION = _resolve_version()

version = VERSION
