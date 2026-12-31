"""Unit tests for noxconfig project configuration and database hooks."""

import unittest
from unittest.mock import (
    Mock,
    patch,
)

from exasol.toolbox.nox.plugin import NoxTasks

import noxconfig

EXASOL_7_VERSION = "7.1.9"
CUSTOM_PORT = 9563


class TestStartDBHook(unittest.TestCase):
    """Test StartDB.pre_integration_tests_hook db_version forwarding."""

    @patch("noxconfig.start_test_db")
    def test_preserves_explicit_7_1_9_db_version(self, mock_start_db: Mock) -> None:
        """An explicit 7.1.9 db_version is forwarded instead of overwritten."""
        session = Mock()
        hook = noxconfig.StartDB()

        hook.pre_integration_tests_hook(
            session=session,
            config=noxconfig.PROJECT_CONFIG,
            context={"port": CUSTOM_PORT, "db_version": EXASOL_7_VERSION},
        )

        mock_start_db.assert_called_once_with(
            session=session,
            port=CUSTOM_PORT,
            db_version=EXASOL_7_VERSION,
        )

    @patch("noxconfig.start_test_db")
    def test_falls_back_to_default_db_version_when_missing_or_none(
        self,
        mock_start_db: Mock,
    ) -> None:
        """Missing or None db_version falls back to DEFAULT_DB_VERSION."""
        session = Mock()
        hook = noxconfig.StartDB()

        for context in ({}, {"db_version": None}, {"db_version": ""}):
            with self.subTest(context=context):
                mock_start_db.reset_mock()
                hook.pre_integration_tests_hook(
                    session=session,
                    config=noxconfig.PROJECT_CONFIG,
                    context=context,
                )
                mock_start_db.assert_called_once_with(
                    session=session,
                    port=noxconfig.DEFAULT_PORT,
                    db_version=noxconfig.DEFAULT_DB_VERSION,
                )


class TestProjectConfig(unittest.TestCase):
    """Test Config matrix dimension aliases, fast defaults, and plugin registration."""

    def test_matrix_dimension_keys_match_plural_fields(self) -> None:
        """Singular matrix dimension keys return the configured version tuples."""
        self.assertEqual(
            noxconfig.PROJECT_CONFIG.python_version,
            noxconfig.PROJECT_CONFIG.python_versions,
        )
        self.assertEqual(
            noxconfig.PROJECT_CONFIG.exasol_version,
            noxconfig.PROJECT_CONFIG.exasol_versions,
        )
        self.assertFalse(noxconfig.PROJECT_CONFIG.has_documentation)

    def test_fast_matrix_defaults_are_contained_in_configured_versions(self) -> None:
        """Fast Matrix defaults come from noxconfig and belong to the full matrix."""
        self.assertEqual(
            noxconfig.PROJECT_CONFIG.fast_python_version,
            noxconfig.PROJECT_CONFIG.python_versions[-1],
        )
        self.assertIn(
            noxconfig.PROJECT_CONFIG.fast_python_version,
            noxconfig.PROJECT_CONFIG.python_versions,
        )
        self.assertEqual(
            noxconfig.PROJECT_CONFIG.fast_exasol_version,
            noxconfig.DEFAULT_DB_VERSION,
        )
        self.assertIn(
            noxconfig.PROJECT_CONFIG.fast_exasol_version,
            noxconfig.PROJECT_CONFIG.exasol_versions,
        )

    @patch("noxconfig.stop_test_db")
    @patch("noxconfig.start_test_db")
    def test_plugin_manager_dispatches_typed_db_hooks(
        self,
        mock_start_db: Mock,
        mock_stop_db: Mock,
    ) -> None:
        """NoxTasks plugin manager invokes StartDB and StopDB hooks cleanly."""
        session = Mock()
        pm = NoxTasks.plugin_manager(noxconfig.PROJECT_CONFIG)

        pm.hook.pre_integration_tests_hook(
            session=session,
            config=noxconfig.PROJECT_CONFIG,
            context={"port": CUSTOM_PORT, "db_version": EXASOL_7_VERSION},
        )
        pm.hook.post_integration_tests_hook(
            session=session,
            config=noxconfig.PROJECT_CONFIG,
            context={},
        )

        mock_start_db.assert_called_once_with(
            session=session,
            port=CUSTOM_PORT,
            db_version=EXASOL_7_VERSION,
        )
        mock_stop_db.assert_called_once_with(session=session)


if __name__ == "__main__":
    unittest.main()
