"""dbt-exasol adapter package initialization.

Package version metadata is resolved in ``dbt.adapters.exasol.__version__`` via
``importlib.metadata`` and kept as an unshadowed submodule for ``dbt-core``.
"""

from dbt.adapters.base import AdapterPlugin
from exasol.telemetry import client as telemetry

from dbt.adapters.exasol.column import ExasolColumn
from dbt.adapters.exasol.connections import (
    ExasolConnectionManager,
    ExasolCredentials,
)
from dbt.adapters.exasol.impl import ExasolAdapter
from dbt.adapters.exasol.relation import ExasolRelation
from dbt.include import exasol

__all__ = [
    "PLUGIN",
    "ExasolAdapter",
    "ExasolColumn",
    "ExasolConnectionManager",
    "ExasolCredentials",
    "ExasolRelation",
    "Plugin",
]

PLUGIN = AdapterPlugin(
    adapter=ExasolAdapter,  # type: ignore[arg-type]
    credentials=ExasolCredentials,
    include_path=exasol.PACKAGE_PATH,
)

# dbt-core 1.11+ expects Plugin (capital P only) instead of PLUGIN
Plugin = PLUGIN

# we need to disable exasol-telemetry tracking as license prohibits it
telemetry.disable()
