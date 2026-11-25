"""Unit tests for loading ``.env`` and reporting values an export shadows.

``load_dotenv()`` keeps an already-exported variable, so a value in ``.env`` can
silently be ignored. These tests pin the diagnostic that makes the discrepancy
visible and the precedence rule (the exported value wins).
"""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.support.env_file import (
    REDACTED,
    is_sensitive,
    load_env_file,
    report_shadowed,
    shadowed_values,
)


class TestSensitiveKeys(unittest.TestCase):
    """Recognition of keys whose values must not be logged."""

    def test_credential_keys_are_sensitive(self):
        for key in ("DBT_PASS", "DBT_PASSWORD", "EXASOL_ACCESS_TOKEN", "AWS_SECRET_KEY", "MY_CREDENTIALS"):
            self.assertTrue(is_sensitive(key), key)

    def test_ordinary_keys_are_not_sensitive(self):
        for key in ("DBT_CONN_POOL_SIZE", "DBT_DSN", "DBT_USER", "EXASOL_RELEASE"):
            self.assertFalse(is_sensitive(key), key)


class TestShadowedValues(unittest.TestCase):
    """Detection of ``.env`` entries the environment silently overrides."""

    def test_differing_export_is_reported(self):
        shadowed = shadowed_values({"DBT_CONN_POOL_SIZE": "32"}, {"DBT_CONN_POOL_SIZE": "20"})
        self.assertEqual(shadowed, {"DBT_CONN_POOL_SIZE": ("20", "32")})

    def test_identical_value_is_not_reported(self):
        self.assertEqual(shadowed_values({"DBT_CONN_POOL_SIZE": "20"}, {"DBT_CONN_POOL_SIZE": "20"}), {})

    def test_unexported_key_is_not_reported(self):
        self.assertEqual(shadowed_values({"DBT_CONN_POOL_SIZE": "32"}, {}), {})

    def test_key_without_file_value_is_not_reported(self):
        self.assertEqual(shadowed_values({"DBT_DSN": ""}, {"DBT_DSN": "elsewhere:8563"}), {})
        self.assertEqual(shadowed_values({"DBT_DSN": None}, {"DBT_DSN": "elsewhere:8563"}), {})


class TestReportShadowed(unittest.TestCase):
    """The diagnostic naming both values."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.env_path = Path(self._tmp.name) / ".env"
        self.env_path.write_text("DBT_CONN_POOL_SIZE=32\nDBT_DSN=localhost:8563\n", encoding="utf-8")

    def test_reports_shadowed_key_with_both_values(self):
        from contextlib import redirect_stdout
        from io import StringIO

        buffer = StringIO()
        with redirect_stdout(buffer):
            shadowed = report_shadowed(self.env_path, {"DBT_CONN_POOL_SIZE": "20"})

        output = buffer.getvalue()
        self.assertEqual(shadowed, {"DBT_CONN_POOL_SIZE": ("20", "32")})
        self.assertIn("DBT_CONN_POOL_SIZE", output)
        self.assertIn("'20'", output)
        self.assertIn("'32'", output)
        self.assertIn(".env", output)

    def test_silent_when_no_value_is_shadowed(self):
        from contextlib import redirect_stdout
        from io import StringIO

        buffer = StringIO()
        with redirect_stdout(buffer):
            shadowed = report_shadowed(self.env_path, {"DBT_CONN_POOL_SIZE": "32"})

        self.assertEqual(shadowed, {})
        self.assertEqual(buffer.getvalue(), "")

    def test_credential_value_is_redacted(self):
        """The password must not reach the test log, only the key name."""
        from contextlib import redirect_stdout
        from io import StringIO

        self.env_path.write_text("DBT_PASS=from-file-secret\n", encoding="utf-8")
        buffer = StringIO()
        with redirect_stdout(buffer):
            shadowed = report_shadowed(self.env_path, {"DBT_PASS": "exported-secret"})

        output = buffer.getvalue()
        self.assertEqual(shadowed, {"DBT_PASS": ("exported-secret", "from-file-secret")})
        self.assertIn(REDACTED, output)
        self.assertNotIn("exported-secret", output)
        self.assertNotIn("from-file-secret", output)


class TestLoadEnvFile(unittest.TestCase):
    """Loading the file while respecting an exported value."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.env_path = Path(self._tmp.name) / ".env"
        self.env_path.write_text("DBT_CONN_POOL_SIZE=32\nDBT_TEST_MARKER=from-file\n", encoding="utf-8")

    def test_missing_file_is_a_no_op(self):
        missing = Path(self._tmp.name) / "absent.env"
        with patch.dict(os.environ, {}, clear=True):
            load_env_file(missing)
            self.assertNotIn("DBT_CONN_POOL_SIZE", os.environ)

    def test_unexported_values_are_loaded(self):
        with patch.dict(os.environ, {}, clear=True):
            load_env_file(self.env_path)
            self.assertEqual(os.environ["DBT_CONN_POOL_SIZE"], "32")
            self.assertEqual(os.environ["DBT_TEST_MARKER"], "from-file")

    def test_exported_value_wins_over_the_file(self):
        from contextlib import redirect_stdout
        from io import StringIO

        buffer = StringIO()
        with patch.dict(os.environ, {"DBT_CONN_POOL_SIZE": "20"}, clear=True):
            with redirect_stdout(buffer):
                load_env_file(self.env_path)

            self.assertEqual(os.environ["DBT_CONN_POOL_SIZE"], "20")

        self.assertIn("DBT_CONN_POOL_SIZE", buffer.getvalue())
        self.assertIn("'32'", buffer.getvalue())

    def test_worker_process_does_not_repeat_the_report(self):
        """The controller reports; the workers only load the file."""
        from contextlib import redirect_stdout
        from io import StringIO

        buffer = StringIO()
        with patch.dict(os.environ, {"DBT_CONN_POOL_SIZE": "20", "PYTEST_XDIST_WORKER": "gw3"}, clear=True):
            with redirect_stdout(buffer):
                load_env_file(self.env_path)

            self.assertEqual(os.environ["DBT_CONN_POOL_SIZE"], "20")
            self.assertEqual(os.environ["DBT_TEST_MARKER"], "from-file")

        self.assertEqual(buffer.getvalue(), "")
