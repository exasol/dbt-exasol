"""Unit tests for dbt-exasol package metadata version resolution."""

import importlib
import sys
import types
import unittest
from importlib.metadata import (
    PackageNotFoundError,
    version,
)
from unittest.mock import patch

from dbt.adapters.exasol.__version__ import (
    DISTRIBUTION_NAME,
    UNKNOWN_VERSION,
)
from dbt.adapters.exasol.__version__ import version as exasol_version

ADAPTER_PACKAGE = "dbt.adapters.exasol"
LEGACY_VERSION_MODULE = "dbt.adapters.exasol.version"
VERSION_MODULE = "dbt.adapters.exasol.__version__"
EXPECTED_MINOR_PREFIX = "1.12."


class TestVersion(unittest.TestCase):
    """Test the adapter version module satisfies dbt-core and metadata contracts."""

    def test_version_is_1_12(self) -> None:
        """Adapter version starts with 1.12. (catches forgotten version bumps)."""
        self.assertTrue(exasol_version.startswith(EXPECTED_MINOR_PREFIX))

    def test_version_matches_package_metadata(self) -> None:
        """The resolved version matches the version declared in pyproject.toml."""
        self.assertEqual(version(DISTRIBUTION_NAME), exasol_version)
        self.assertNotEqual(UNKNOWN_VERSION, exasol_version)

    def test_version_module_satisfies_dbt_adapter_contract(self) -> None:
        """dbt.adapters.exasol.__version__ remains an unshadowed submodule.

        Verifies both dbt-core's dynamic ``importlib.import_module`` lookup and
        direct ``import dbt.adapters.exasol.__version__`` access after importing
        ``dbt.adapters.exasol`` resolve to the submodule exposing ``.version``
        and ``.VERSION``.
        """
        adapter_package = importlib.import_module(ADAPTER_PACKAGE)
        module = importlib.import_module(VERSION_MODULE)
        import dbt.adapters.exasol.__version__ as direct_submodule

        self.assertIsInstance(module, types.ModuleType)
        self.assertIs(direct_submodule, module)
        self.assertIs(adapter_package.__version__, module)
        self.assertIs(sys.modules[VERSION_MODULE], module)
        self.assertEqual(module.version, exasol_version)
        self.assertEqual(module.VERSION, exasol_version)

    def test_no_legacy_version_module(self) -> None:
        """The generated version.py module was removed in favour of package metadata."""
        with self.assertRaises(ModuleNotFoundError):
            importlib.import_module(LEGACY_VERSION_MODULE)

    def test_unknown_fallback_when_package_metadata_is_missing(self) -> None:
        """Uninstalled metadata falls back to 'unknown' without mutating module state."""
        version_module = importlib.import_module(VERSION_MODULE)

        with patch.object(
            version_module,
            "_distribution_version",
            side_effect=PackageNotFoundError(DISTRIBUTION_NAME),
        ):
            self.assertEqual(version_module._resolve_version(), UNKNOWN_VERSION)

        self.assertEqual(version_module.version, exasol_version)


if __name__ == "__main__":
    unittest.main()
