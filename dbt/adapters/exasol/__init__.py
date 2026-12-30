"""dbt-exasol adapter package initialization.

The ``__version__`` submodule must stay importable as a module because dbt-core reads
its ``version`` attribute (dbt.adapters.factory, dbt.adapters.base.impl, dbt.version).
The RELATIVE import below is what makes both access paths work at once:

* it imports this package's own ``__version__`` module (recorded in ``sys.modules``
  as ``dbt.adapters.exasol.__version__``) before the package attribute is bound, and
* binding the string afterwards makes ``dbt.adapters.exasol.__version__`` the version
  string while ``importlib.import_module("dbt.adapters.exasol.__version__")`` (the form
  dbt-core uses) still returns the module and does not overwrite the attribute.

Use the relative form, not ``from dbt.adapters.exasol.__version__ import ...``: the
dotted form would also import and overwrite dbt-core's own ``dbt`` package namespace.
It must stay below the other adapter imports (isort groups relative imports last).

Caveat: a plain ``import dbt.adapters.exasol.__version__ as x`` executed after this
package was already imported resolves to the string, not to the module.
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

from .__version__ import VERSION as __version__

__all__ = [
    "PLUGIN",
    "__version__",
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
