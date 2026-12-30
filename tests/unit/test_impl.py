"""Unit tests for ExasolAdapter methods."""

import importlib
import sys
import types
import unittest
from importlib.metadata import (
    PackageNotFoundError,
    version,
)
from unittest.mock import (
    Mock,
    patch,
)

import agate
from dbt.adapters.capability import (
    Capability,
    Support,
)
from dbt_common.exceptions import (
    CompilationError,
    DbtRuntimeError,
)

import dbt.adapters.exasol as exasol_adapter
from dbt.adapters.exasol import ExasolAdapter
from dbt.adapters.exasol import __version__ as exasol_version
from dbt.adapters.exasol.__version__ import (
    DISTRIBUTION_NAME,
    UNKNOWN_VERSION,
)

ADAPTER_PACKAGE = "dbt.adapters.exasol"
LEGACY_VERSION_MODULE = "dbt.adapters.exasol.version"
VERSION_MODULE = "dbt.adapters.exasol.__version__"


class TestIsValidIdentifier(unittest.TestCase):
    """Test is_valid_identifier static method."""

    def test_valid_identifier_alpha_start(self):
        """Test is_valid_identifier with alphabetic start."""
        self.assertTrue(ExasolAdapter.is_valid_identifier("table_name"))

    def test_valid_identifier_alphanumeric(self):
        """Test is_valid_identifier with alphanumeric characters."""
        self.assertTrue(ExasolAdapter.is_valid_identifier("table123"))

    def test_valid_identifier_with_underscore(self):
        """Test is_valid_identifier with underscore."""
        self.assertTrue(ExasolAdapter.is_valid_identifier("table_name_123"))

    def test_valid_identifier_with_hash(self):
        """Test is_valid_identifier with hash character."""
        self.assertTrue(ExasolAdapter.is_valid_identifier("table#name"))

    def test_valid_identifier_with_dollar(self):
        """Test is_valid_identifier with dollar character."""
        self.assertTrue(ExasolAdapter.is_valid_identifier("table$name"))

    def test_valid_identifier_single_char(self):
        """Test is_valid_identifier with single alphabetic character."""
        self.assertTrue(ExasolAdapter.is_valid_identifier("T"))

    def test_invalid_identifier_numeric_start(self):
        """Test is_valid_identifier returns False when starting with number."""
        self.assertFalse(ExasolAdapter.is_valid_identifier("123table"))

    def test_invalid_identifier_special_char_start(self):
        """Test is_valid_identifier returns False when starting with special char."""
        self.assertFalse(ExasolAdapter.is_valid_identifier("_table"))
        self.assertFalse(ExasolAdapter.is_valid_identifier("#table"))

    def test_invalid_identifier_invalid_special_chars(self):
        """Test is_valid_identifier returns False with invalid special characters."""
        self.assertFalse(ExasolAdapter.is_valid_identifier("table-name"))
        self.assertFalse(ExasolAdapter.is_valid_identifier("table.name"))
        self.assertFalse(ExasolAdapter.is_valid_identifier("table@name"))

    def test_invalid_identifier_empty_string(self):
        """Test is_valid_identifier returns False for empty string."""
        self.assertFalse(ExasolAdapter.is_valid_identifier(""))

    def test_valid_identifier_all_special_chars(self):
        """Test is_valid_identifier with all valid special characters."""
        self.assertTrue(ExasolAdapter.is_valid_identifier("a#$_123"))


class TestMakeMatchKwargs(unittest.TestCase):
    """Test _make_match_kwargs method."""

    def setUp(self):
        """Set up test adapter with mock config."""
        mock_config = Mock()
        mock_config.quoting = {
            "database": False,
            "schema": False,
            "identifier": False,
        }
        self.adapter = Mock(spec=ExasolAdapter)
        self.adapter.config = mock_config
        # Call the real _make_match_kwargs method
        self.adapter._make_match_kwargs = lambda *args: ExasolAdapter._make_match_kwargs(self.adapter, *args)

    def test_make_match_kwargs_no_quoting(self):
        """Test _make_match_kwargs converts to lowercase when quoting is False."""
        self.adapter.config = Mock()
        self.adapter.config.quoting = {
            "database": False,
            "schema": False,
            "identifier": False,
        }

        result = self.adapter._make_match_kwargs("DB", "SCHEMA", "TABLE")

        self.assertEqual(result["schema"], "schema")
        self.assertEqual(result["identifier"], "table")
        self.assertNotIn("database", result)

    def test_make_match_kwargs_with_quoting(self):
        """Test _make_match_kwargs preserves case when quoting is True."""
        self.adapter.config = Mock()
        self.adapter.config.quoting = {
            "database": True,
            "schema": True,
            "identifier": True,
        }

        result = self.adapter._make_match_kwargs("DB", "SCHEMA", "TABLE")

        self.assertEqual(result["schema"], "SCHEMA")
        self.assertEqual(result["identifier"], "TABLE")

    def test_make_match_kwargs_mixed_quoting(self):
        """Test _make_match_kwargs with mixed quoting settings."""
        self.adapter.config = Mock()
        self.adapter.config.quoting = {
            "database": False,
            "schema": True,
            "identifier": False,
        }

        result = self.adapter._make_match_kwargs("DB", "SCHEMA", "TABLE")

        self.assertEqual(result["schema"], "SCHEMA")
        self.assertEqual(result["identifier"], "table")

    def test_make_match_kwargs_with_none_values(self):
        """Test _make_match_kwargs filters out None values."""
        self.adapter.config = Mock()
        self.adapter.config.quoting = {
            "database": False,
            "schema": False,
            "identifier": False,
        }

        result = self.adapter._make_match_kwargs(None, "schema", None)

        self.assertEqual(result, {"schema": "schema"})
        self.assertNotIn("identifier", result)
        self.assertNotIn("database", result)


class TestConvertNumberType(unittest.TestCase):
    """Test convert_number_type class method."""

    def test_convert_number_type_with_decimals(self):
        """Test convert_number_type returns 'float' when decimals present."""
        # Create a mock agate table with decimal values
        mock_table = Mock(spec=agate.Table)
        mock_table.aggregate.return_value = 2  # Has decimals
        mock_table.rows = [1]  # Non-empty

        result = ExasolAdapter.convert_number_type(mock_table, 0)

        self.assertEqual(result, "float")
        mock_table.aggregate.assert_called_once()

    def test_convert_number_type_without_decimals(self):
        """Test convert_number_type returns 'integer' when no decimals."""
        mock_table = Mock(spec=agate.Table)
        mock_table.aggregate.return_value = 0  # No decimals
        mock_table.rows = [1]  # Non-empty

        result = ExasolAdapter.convert_number_type(mock_table, 0)

        self.assertEqual(result, "integer")

    # --- task 2.2: zero-row (--empty) path ---

    def test_convert_number_type_zero_row_table_returns_float(self):
        """Task 2.2: zero-row agate Number column must not degrade to integer.

        When ``dbt seed --empty`` is used dbt-core calls ``table.limit(0)``,
        producing an agate table with the inferred column types but no data
        rows.  ``agate.MaxPrecision`` returns 0 for every column on such a
        table, which would wrongly emit ``integer`` for decimal columns.  The
        hardened implementation must return ``float`` in this case.
        """
        table = agate.Table(
            [],
            column_names=["amount"],
            column_types=[agate.Number()],
        )
        self.assertEqual(len(table.rows), 0)
        result = ExasolAdapter.convert_number_type(table, 0)
        self.assertEqual(result, "float")

    # --- task 2.3: populated path is unchanged ---

    def test_convert_number_type_populated_decimal_returns_float(self):
        """Task 2.3: populated table with decimal values must return 'float'."""
        table = agate.Table(
            [["1.5"], ["2.75"]],
            column_names=["amount"],
            column_types=[agate.Number()],
        )
        result = ExasolAdapter.convert_number_type(table, 0)
        self.assertEqual(result, "float")

    def test_convert_number_type_populated_integer_returns_integer(self):
        """Task 2.3: populated table with whole-number values must return 'integer'."""
        table = agate.Table(
            [["1"], ["2"], ["3"]],
            column_names=["count"],
            column_types=[agate.Number()],
        )
        result = ExasolAdapter.convert_number_type(table, 0)
        self.assertEqual(result, "integer")


class TestTimestampAddSql(unittest.TestCase):
    """Test timestamp_add_sql method."""

    def setUp(self):
        """Set up test adapter."""
        self.adapter = Mock(spec=ExasolAdapter)
        # Call the real timestamp_add_sql method
        self.adapter.timestamp_add_sql = lambda *args, **kwargs: ExasolAdapter.timestamp_add_sql(
            self.adapter, *args, **kwargs
        )

    def test_timestamp_add_sql_default(self):
        """Test timestamp_add_sql with default parameters."""
        result = self.adapter.timestamp_add_sql("created_at")
        self.assertEqual(result, "created_at + interval '1' hour")

    def test_timestamp_add_sql_custom_number(self):
        """Test timestamp_add_sql with custom number."""
        result = self.adapter.timestamp_add_sql("created_at", 5)
        self.assertEqual(result, "created_at + interval '5' hour")

    def test_timestamp_add_sql_custom_interval(self):
        """Test timestamp_add_sql with custom interval."""
        result = self.adapter.timestamp_add_sql("created_at", 1, "day")
        self.assertEqual(result, "created_at + interval '1' day")

    def test_timestamp_add_sql_minutes(self):
        """Test timestamp_add_sql with minutes interval."""
        result = self.adapter.timestamp_add_sql("updated_at", 30, "minute")
        self.assertEqual(result, "updated_at + interval '30' minute")


class TestQuoteSeedColumn(unittest.TestCase):
    """Test quote_seed_column method."""

    def setUp(self):
        """Set up test adapter."""
        self.adapter = Mock(spec=ExasolAdapter)
        self.adapter.quote = Mock(side_effect=lambda x: f'"{x}"')
        # Call the real quote_seed_column method
        self.adapter.quote_seed_column = lambda *args: ExasolAdapter.quote_seed_column(self.adapter, *args)

    def test_quote_seed_column_with_true(self):
        """Test quote_seed_column with quote_config=True."""
        result = self.adapter.quote_seed_column("column_name", True)
        self.assertEqual(result, '"column_name"')

    def test_quote_seed_column_with_false(self):
        """Test quote_seed_column with quote_config=False."""
        result = self.adapter.quote_seed_column("column_name", False)
        self.assertEqual(result, "column_name")

    def test_quote_seed_column_with_none(self):
        """Test quote_seed_column with quote_config=None for non-keyword column."""
        # Setup mock for should_identifier_be_quoted to return False for non-keywords
        self.adapter.should_identifier_be_quoted = lambda x, y=None: False
        result = self.adapter.quote_seed_column("column_name", None)
        self.assertEqual(result, "column_name")

    def test_quote_seed_column_with_invalid_type(self):
        """Test quote_seed_column raises error with invalid type."""
        # Setup mock for should_identifier_be_quoted (needed to reach the else branch)
        self.adapter.should_identifier_be_quoted = lambda x, y=None: False
        with self.assertRaises(CompilationError) as context:
            self.adapter.quote_seed_column("column_name", "invalid")
        self.assertIn("invalid type", str(context.exception))

    def test_quote_seed_column_with_keyword(self):
        """Test quote_seed_column automatically quotes SQL keywords."""
        # Setup mock for should_identifier_be_quoted
        self.adapter.should_identifier_be_quoted = lambda x, y=None: x.upper() in [
            "ORDER",
            "STATE",
            "FROM",
            "USER",
        ]

        # Test that keywords are quoted even with quote_config=None
        result = self.adapter.quote_seed_column("order", None)
        self.assertEqual(result, '"order"')

        result = self.adapter.quote_seed_column("state", None)
        self.assertEqual(result, '"state"')

        result = self.adapter.quote_seed_column("from", None)
        self.assertEqual(result, '"from"')

        result = self.adapter.quote_seed_column("user", None)
        self.assertEqual(result, '"user"')

    def test_quote_seed_column_with_non_keyword(self):
        """Test quote_seed_column doesn't quote non-keywords unless configured."""
        # Setup mock for should_identifier_be_quoted
        self.adapter.should_identifier_be_quoted = lambda x, y=None: x.upper() in [
            "ORDER",
            "STATE",
        ]

        # Test that non-keywords are not quoted with quote_config=None
        result = self.adapter.quote_seed_column("regular_column", None)
        self.assertEqual(result, "regular_column")

        # But they are quoted with quote_config=True
        result = self.adapter.quote_seed_column("regular_column", True)
        self.assertEqual(result, '"regular_column"')


class TestListRelationsWithoutCaching(unittest.TestCase):
    """Test list_relations_without_caching method."""

    def setUp(self):
        """Set up test adapter."""
        self.adapter = Mock(spec=ExasolAdapter)
        self.adapter.Relation = ExasolAdapter.Relation
        self.adapter.config = Mock()
        self.adapter.config.quoting = {
            "database": False,
            "schema": False,
            "identifier": False,
        }

    def test_list_relations_without_caching_basic(self):
        """Test list_relations_without_caching with basic results."""
        # Mock the macro results
        self.adapter.execute_macro = Mock(
            return_value=[
                ("DB", "table1", "schema1", "table"),
                ("DB", "view1", "schema1", "view"),
            ]
        )

        schema_relation = Mock()
        result = ExasolAdapter.list_relations_without_caching(self.adapter, schema_relation)

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0].identifier, "table1")
        self.assertEqual(result[0].schema, "schema1")
        self.assertEqual(result[1].identifier, "view1")

        self.adapter.execute_macro.assert_called_once_with(
            "list_relations_without_caching",
            kwargs={"schema_relation": schema_relation},
        )

    def test_list_relations_without_caching_external_type(self):
        """Test list_relations_without_caching handles external type."""
        # Mock the macro results with an unknown type
        self.adapter.execute_macro = Mock(
            return_value=[
                ("DB", "external_table", "schema1", "unknown_type"),
            ]
        )

        schema_relation = Mock()
        result = ExasolAdapter.list_relations_without_caching(self.adapter, schema_relation)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].identifier, "external_table")


class TestValidIncrementalStrategies(unittest.TestCase):
    """Test valid_incremental_strategies method."""

    def test_valid_incremental_strategies(self):
        """Test valid_incremental_strategies returns expected strategies."""
        adapter = Mock(spec=ExasolAdapter)
        adapter.valid_incremental_strategies = lambda: ExasolAdapter.valid_incremental_strategies(adapter)
        strategies = adapter.valid_incremental_strategies()

        expected = ["append", "merge", "delete+insert", "microbatch"]
        self.assertEqual(strategies, expected)


class TestDateFunction(unittest.TestCase):
    """Test date_function class method."""

    def test_date_function(self):
        """Test date_function returns current_timestamp()."""
        result = ExasolAdapter.date_function()
        self.assertEqual(result, "current_timestamp()")


class TestIsCancelable(unittest.TestCase):
    """Test is_cancelable class method."""

    def test_is_cancelable(self):
        """Test is_cancelable returns False."""
        result = ExasolAdapter.is_cancelable()
        self.assertFalse(result)


class TestConvertTextType(unittest.TestCase):
    """Test convert_text_type class method."""

    def test_convert_text_type(self):
        """Test convert_text_type returns varchar with max size."""
        result = ExasolAdapter.convert_text_type(Mock(), 0)
        self.assertEqual(result, "varchar(2000000)")


class TestShouldIdentifierBeQuoted(unittest.TestCase):
    """Test should_identifier_be_quoted method."""

    def setUp(self):
        """Reset keywords cache before each test."""
        ExasolAdapter._exasol_keywords = None

    def test_should_identifier_be_quoted_fetches_keywords(self):
        """Test should_identifier_be_quoted fetches keywords from DB."""
        adapter = Mock()
        mock_handle = Mock()
        mock_handle.meta.list_sql_keywords.return_value = ["SELECT", "FROM", "WHERE"]
        mock_connection = Mock()
        mock_connection.handle = mock_handle
        adapter.connections = Mock()
        adapter.connections.get_thread_connection.return_value = mock_connection

        result = ExasolAdapter.should_identifier_be_quoted(adapter, "select")

        self.assertTrue(result)
        mock_handle.meta.list_sql_keywords.assert_called_once()

    def test_should_identifier_be_quoted_keyword(self):
        """Test should_identifier_be_quoted returns True for keywords."""
        with patch.object(ExasolAdapter, "_exasol_keywords", new=["SELECT", "FROM", "WHERE"]):
            adapter = Mock()
            adapter.connections = Mock()
            adapter.connections.get_thread_connection = Mock()

            result = ExasolAdapter.should_identifier_be_quoted(adapter, "select")
            self.assertTrue(result)

    def test_should_identifier_be_quoted_invalid_identifier(self):
        """Test should_identifier_be_quoted returns True for invalid identifiers."""
        with patch.object(ExasolAdapter, "_exasol_keywords", new=[]):
            adapter = Mock()
            adapter.connections = Mock()
            adapter.connections.get_thread_connection = Mock()
            adapter.is_valid_identifier = ExasolAdapter.is_valid_identifier

            result = ExasolAdapter.should_identifier_be_quoted(adapter, "123invalid")
            self.assertTrue(result)

    def test_should_identifier_be_quoted_with_model_column_dict_quote_true(self):
        """Test should_identifier_be_quoted with model column dict."""
        with patch.object(ExasolAdapter, "_exasol_keywords", new=[]):
            adapter = Mock()
            adapter.connections = Mock()
            adapter.connections.get_thread_connection = Mock()
            adapter.is_valid_identifier = ExasolAdapter.is_valid_identifier

            models_column_dict = {"col1": {"quote": True}}
            result = ExasolAdapter.should_identifier_be_quoted(adapter, "col1", models_column_dict)
            self.assertTrue(result)

    def test_should_identifier_be_quoted_with_quoted_column_in_dict(self):
        """Test should_identifier_be_quoted checks quoted identifier in dict."""
        with patch.object(ExasolAdapter, "_exasol_keywords", new=[]):
            adapter = Mock()
            adapter.connections = Mock()
            adapter.connections.get_thread_connection = Mock()
            adapter.is_valid_identifier = ExasolAdapter.is_valid_identifier
            adapter.quote = lambda x: f'"{x}"'

            models_column_dict = {'"col1"': {"quote": True}}
            result = ExasolAdapter.should_identifier_be_quoted(adapter, "col1", models_column_dict)
            self.assertTrue(result)

    def test_should_identifier_be_quoted_returns_false_for_valid_non_keyword(self):
        """Test should_identifier_be_quoted returns False for valid non-keyword."""
        with patch.object(ExasolAdapter, "_exasol_keywords", new=[]):
            adapter = Mock()
            adapter.connections = Mock()
            adapter.connections.get_thread_connection = Mock()
            adapter.is_valid_identifier = ExasolAdapter.is_valid_identifier

            result = ExasolAdapter.should_identifier_be_quoted(adapter, "regular_column")
            self.assertFalse(result)


class TestCheckAndQuoteIdentifier(unittest.TestCase):
    """Test check_and_quote_identifier method."""

    def setUp(self):
        """Reset keywords cache before each test."""
        ExasolAdapter._exasol_keywords = None

    def test_check_and_quote_identifier_needs_quoting(self):
        """Test check_and_quote_identifier quotes when needed."""
        adapter = Mock(spec=ExasolAdapter)
        adapter.should_identifier_be_quoted = Mock(return_value=True)
        adapter.quote = Mock(side_effect=lambda x: f'"{x}"')

        result = ExasolAdapter.check_and_quote_identifier(adapter, "order")
        self.assertEqual(result, '"order"')

    def test_check_and_quote_identifier_no_quoting(self):
        """Test check_and_quote_identifier doesn't quote when not needed."""
        adapter = Mock(spec=ExasolAdapter)
        adapter.should_identifier_be_quoted = Mock(return_value=False)

        result = ExasolAdapter.check_and_quote_identifier(adapter, "regular_column")
        self.assertEqual(result, "regular_column")


class TestGetFilteredCatalog(unittest.TestCase):
    """Test get_filtered_catalog method."""

    def test_get_filtered_catalog_with_no_relations(self):
        """Test get_filtered_catalog uses traditional method when relations is None."""
        adapter = Mock(spec=ExasolAdapter)
        mock_catalog = Mock(spec=agate.Table)
        adapter.get_catalog.return_value = (mock_catalog, [])

        result, exceptions = ExasolAdapter.get_filtered_catalog(
            adapter,
            relation_configs=[],
            used_schemas=frozenset(),
            relations=None,
        )

        adapter.get_catalog.assert_called_once()
        self.assertEqual(result, mock_catalog)

    def test_get_filtered_catalog_with_many_relations(self):
        """Test get_filtered_catalog uses traditional method with >100 relations."""
        adapter = Mock(spec=ExasolAdapter)
        adapter.supports = Mock(return_value=True)
        mock_catalog = Mock(spec=agate.Table)
        adapter.get_catalog.return_value = (mock_catalog, [])

        # Create 101 relations
        relations = {Mock(schema="test", identifier=f"table{i}") for i in range(101)}

        result, exceptions = ExasolAdapter.get_filtered_catalog(
            adapter,
            relation_configs=[],
            used_schemas=frozenset(),
            relations=relations,
        )

        adapter.get_catalog.assert_called_once()

    def test_get_filtered_catalog_with_few_relations_and_capability(self):
        """Test get_filtered_catalog uses new method with <100 relations."""
        adapter = Mock(spec=ExasolAdapter)
        adapter.supports = Mock(return_value=True)
        mock_catalog = Mock(spec=agate.Table)
        adapter.get_catalog_by_relations.return_value = (mock_catalog, [])

        relations = {Mock(schema="test", identifier="table1")}

        result, exceptions = ExasolAdapter.get_filtered_catalog(
            adapter,
            relation_configs=[],
            used_schemas=frozenset(),
            relations=relations,
        )

        adapter.get_catalog_by_relations.assert_called_once()

    def test_get_filtered_catalog_without_capability(self):
        """Test get_filtered_catalog uses traditional method without capability."""
        adapter = Mock(spec=ExasolAdapter)
        adapter.supports = Mock(return_value=False)
        mock_catalog = Mock(spec=agate.Table)
        adapter.get_catalog.return_value = (mock_catalog, [])

        relations = {Mock(schema="test", identifier="table1")}

        result, exceptions = ExasolAdapter.get_filtered_catalog(
            adapter,
            relation_configs=[],
            used_schemas=frozenset(),
            relations=relations,
        )

        adapter.get_catalog.assert_called_once()

    def test_get_filtered_catalog_filters_relations(self):
        """Test get_filtered_catalog filters catalog by relations."""
        adapter = Mock(spec=ExasolAdapter)
        adapter.supports = Mock(return_value=True)

        # Create mock catalog with rows
        mock_filtered_catalog = Mock(spec=agate.Table)
        mock_catalog = Mock(spec=agate.Table)
        mock_catalog.where.return_value = mock_filtered_catalog

        adapter.get_catalog_by_relations.return_value = (mock_catalog, [])

        relation1 = Mock(schema="schema1", identifier="table1")
        relations = {relation1}

        result, exceptions = ExasolAdapter.get_filtered_catalog(
            adapter,
            relation_configs=[],
            used_schemas=frozenset(),
            relations=relations,
        )

        mock_catalog.where.assert_called_once()

    def test_get_filtered_catalog_with_empty_catalog(self):
        """Test get_filtered_catalog handles empty catalog."""
        adapter = Mock(spec=ExasolAdapter)
        adapter.supports = Mock(return_value=True)
        mock_catalog = None
        adapter.get_catalog_by_relations.return_value = (mock_catalog, [])

        relations = {Mock(schema="test", identifier="table1")}

        result, exceptions = ExasolAdapter.get_filtered_catalog(
            adapter,
            relation_configs=[],
            used_schemas=frozenset(),
            relations=relations,
        )

        # Should not call where on None catalog
        self.assertIsNone(result)

    def test_get_filtered_catalog_in_map_filters_matching_rows(self):
        """Test in_map inner function filters catalog rows by relation schema/identifier."""
        adapter = Mock(spec=ExasolAdapter)
        adapter.supports = Mock(return_value=True)

        # Create a real agate table as the catalog so in_map() actually executes
        catalog = agate.Table(
            [
                ["SCHEMA1", "TABLE1"],
                ["SCHEMA1", "TABLE2"],
                ["SCHEMA2", "TABLE3"],
            ],
            column_names=["table_schema", "table_name"],
            column_types=[agate.Text(), agate.Text()],
        )
        adapter.get_catalog_by_relations.return_value = (catalog, [])

        # Only request schema1/table1
        relation1 = Mock(schema="schema1", identifier="table1")
        relations = {relation1}

        result, exceptions = ExasolAdapter.get_filtered_catalog(
            adapter,
            relation_configs=[],
            used_schemas=frozenset(),
            relations=relations,
        )

        # Only the matching row should remain
        self.assertEqual(len(result), 1)
        self.assertEqual(result.rows[0]["table_schema"], "SCHEMA1")
        self.assertEqual(result.rows[0]["table_name"], "TABLE1")

    def test_get_filtered_catalog_in_map_with_none_schema_and_identifier(self):
        """Test in_map handles None schema and identifier in catalog rows."""
        adapter = Mock(spec=ExasolAdapter)
        adapter.supports = Mock(return_value=True)

        # Create catalog with None values in schema/name columns
        catalog = agate.Table(
            [
                [None, None],
                ["SCHEMA1", "TABLE1"],
            ],
            column_names=["table_schema", "table_name"],
            column_types=[agate.Text(), agate.Text()],
        )
        adapter.get_catalog_by_relations.return_value = (catalog, [])

        # Relation with None schema and identifier
        relation_with_nones = Mock(schema=None, identifier=None)
        relations = {relation_with_nones}

        result, exceptions = ExasolAdapter.get_filtered_catalog(
            adapter,
            relation_configs=[],
            used_schemas=frozenset(),
            relations=relations,
        )

        # Only the row with None/None should match
        self.assertEqual(len(result), 1)
        self.assertIsNone(result.rows[0]["table_schema"])
        self.assertIsNone(result.rows[0]["table_name"])


class TestPythonModelNotSupported(unittest.TestCase):
    """Test Python model not supported methods."""

    def test_default_python_submission_method_not_implemented(self):
        """Test default_python_submission_method raises NotImplementedError."""
        adapter = ExasolAdapter(Mock(), Mock())

        with self.assertRaises(NotImplementedError) as context:
            _ = adapter.default_python_submission_method

        self.assertIn("Python models are not supported", str(context.exception))

    def test_python_submission_helpers_not_implemented(self):
        """Test python_submission_helpers raises NotImplementedError."""
        adapter = ExasolAdapter(Mock(), Mock())

        with self.assertRaises(NotImplementedError) as context:
            _ = adapter.python_submission_helpers

        self.assertIn("Python models are not supported", str(context.exception))

    def test_generate_python_submission_response_not_implemented(self):
        """Test generate_python_submission_response raises NotImplementedError."""
        adapter = ExasolAdapter(Mock(), Mock())

        with self.assertRaises(NotImplementedError) as context:
            adapter.generate_python_submission_response(None)

        self.assertIn("Python models are not supported", str(context.exception))


# Column shape produced by exasol__get_catalog_results_sql (and therefore by the
# single-relation macro, since it delegates to exasol__get_catalog_relations).
_CATALOG_COLUMNS = [
    "table_owner",
    "table_type",
    "table_comment",
    "table_database",
    "table_schema",
    "table_name",
    "column_name",
    "column_index",
    "column_type",
    "column_comment",
]


def _catalog_table(rows):
    return agate.Table(rows, column_names=_CATALOG_COLUMNS)


class TestGetCatalogForSingleRelation(unittest.TestCase):
    """Test get_catalog_for_single_relation method."""

    def _adapter_with_macro_result(self, table):
        adapter = Mock(spec=ExasolAdapter)
        adapter.execute_macro = Mock(return_value=table)
        # Use the real classmethod filter so the test exercises the same
        # post-processing as the full-schema get_catalog path.
        adapter._catalog_filter_table = ExasolAdapter._catalog_filter_table
        adapter.get_catalog_for_single_relation = lambda relation: ExasolAdapter.get_catalog_for_single_relation(
            adapter, relation
        )
        return adapter

    def test_returns_catalog_table_with_columns(self):
        """Single-relation path returns a populated CatalogTable."""
        table = _catalog_table(
            [
                ["OWNER", "TABLE", "a table", "DB", "MYSCHEMA", "MYTABLE", "ID", 1, "INTEGER", ""],
                ["OWNER", "TABLE", "a table", "DB", "MYSCHEMA", "MYTABLE", "NAME", 2, "VARCHAR", ""],
            ]
        )
        adapter = self._adapter_with_macro_result(table)
        relation = Mock(database="DB", schema="MYSCHEMA", identifier="MYTABLE")

        result = adapter.get_catalog_for_single_relation(relation)

        self.assertIsNotNone(result)
        self.assertEqual(result.metadata.name, "MYTABLE")
        self.assertEqual(result.metadata.schema, "MYSCHEMA")
        self.assertEqual(result.metadata.type, "TABLE")
        self.assertEqual(set(result.columns.keys()), {"ID", "NAME"})
        self.assertEqual(result.columns["ID"].index, 1)
        self.assertEqual(result.columns["NAME"].type, "VARCHAR")
        adapter.execute_macro.assert_called_once_with("get_catalog_for_single_relation", kwargs={"relation": relation})

    def test_column_shape_matches_full_schema_path(self):
        """Macro output column names match the full-schema catalog result columns."""
        table = _catalog_table([["OWNER", "VIEW", "", "DB", "MYSCHEMA", "MYVIEW", "COL", 1, "INTEGER", ""]])
        adapter = self._adapter_with_macro_result(table)
        relation = Mock(database="DB", schema="MYSCHEMA", identifier="MYVIEW")

        result = adapter.get_catalog_for_single_relation(relation)

        # The CatalogTable is built from the same column set get_catalog produces.
        self.assertEqual(list(table.column_names), _CATALOG_COLUMNS)
        self.assertEqual(result.metadata.type, "VIEW")

    def test_returns_none_for_missing_relation(self):
        """Zero rows -> None (not an exception)."""
        table = _catalog_table([])
        adapter = self._adapter_with_macro_result(table)
        relation = Mock(database="DB", schema="MYSCHEMA", identifier="GONE")

        self.assertIsNone(adapter.get_catalog_for_single_relation(relation))


class TestCapabilities(unittest.TestCase):
    """Test that every Capability enum value is declared (parity spec)."""

    def test_all_capabilities_declared(self):
        """Every Capability enum value has an explicit entry; none left Unknown."""
        declared = {key for key in ExasolAdapter._capabilities}
        self.assertEqual(declared, set(Capability))

    def test_microbatch_concurrency_unsupported(self):
        """MicrobatchConcurrency is explicitly Unsupported."""
        cap = ExasolAdapter._capabilities[Capability.MicrobatchConcurrency]
        self.assertEqual(cap.support, Support.Unsupported)

    def test_single_relation_and_batch_full(self):
        """GetCatalogForSingleRelation and TableLastModifiedMetadataBatch are Full."""
        caps = ExasolAdapter._capabilities
        self.assertEqual(caps[Capability.GetCatalogForSingleRelation].support, Support.Full)
        self.assertEqual(caps[Capability.TableLastModifiedMetadataBatch].support, Support.Full)


class TestBehaviorFlags(unittest.TestCase):
    """Test _behavior_flags scaffolding."""

    def test_behavior_flags_empty(self):
        """_behavior_flags returns [] and has a docstring."""
        adapter = ExasolAdapter(Mock(), Mock())
        self.assertEqual(adapter._behavior_flags, [])
        self.assertIsNotNone(ExasolAdapter._behavior_flags.fget.__doc__)


class TestBuildCatalogRelation(unittest.TestCase):
    """Test catalog-integration rejection."""

    def test_no_catalog_returns_none(self):
        """A model without a catalog config returns None (no error)."""
        adapter = ExasolAdapter(Mock(), Mock())
        config = Mock()
        config.config = {}
        self.assertIsNone(adapter.build_catalog_relation(config))

    def test_catalog_config_raises_clear_error(self):
        """A model setting config(catalog=...) raises a clear Exasol error."""
        adapter = ExasolAdapter(Mock(), Mock())
        config = Mock()
        config.config = {"catalog": "some_iceberg_catalog"}
        with self.assertRaises(DbtRuntimeError) as context:
            adapter.build_catalog_relation(config)
        self.assertIn("Exasol", str(context.exception))
        self.assertIn("catalog", str(context.exception).lower())


class TestCatalogIntegrationBuildRelation(unittest.TestCase):
    """Test ExasolCatalogIntegration.build_relation rejection (impl.py:65)."""

    def test_build_relation_raises_clear_error(self):
        """build_relation raises DbtRuntimeError explaining Exasol doesn't support catalogs."""
        from dbt.adapters.exasol.impl import (
            CATALOG_INTEGRATION_NOT_SUPPORTED,
            ExasolNoOpCatalogIntegration,
        )

        catalog_config = Mock()
        integration = ExasolNoOpCatalogIntegration(catalog_config)
        config = Mock()  # RelationConfig

        with self.assertRaises(DbtRuntimeError) as context:
            integration.build_relation(config)

        self.assertIn(CATALOG_INTEGRATION_NOT_SUPPORTED, str(context.exception))


class TestVersion(unittest.TestCase):
    """Test the adapter version reflects the dbt-core minor parity claim."""

    def test_version_is_1_12(self):
        """Adapter version starts with 1.12. (catches forgotten version bumps)."""
        self.assertTrue(exasol_version.startswith("1.12."))

    def test_version_matches_package_metadata(self):
        """The exported __version__ must match the version declared in pyproject.toml."""
        self.assertEqual(version(DISTRIBUTION_NAME), exasol_version)
        self.assertNotEqual(UNKNOWN_VERSION, exasol_version)

    def test_version_module_satisfies_dbt_adapter_contract(self):
        """dbt-core imports this module dynamically and reads its ``.version`` attribute.

        Use the same access path as dbt-core (dbt.adapters.factory._adapter_version,
        dbt.adapters.base.impl.get_adapter_run_info, dbt.version): import_module().
        A plain `import dbt.adapters.exasol.__version__ as x` would bind the package
        attribute (the string) instead of the module once the package is imported.
        The package exports the version as a string, and importing the submodule
        afterwards must not overwrite that export.
        """
        adapter_package = importlib.import_module(ADAPTER_PACKAGE)
        module = importlib.import_module(VERSION_MODULE)

        self.assertIsInstance(module, types.ModuleType)
        self.assertEqual(module.version, exasol_version)
        self.assertEqual(module.VERSION, exasol_version)
        self.assertIs(sys.modules[VERSION_MODULE], module)

        self.assertIsInstance(adapter_package.__version__, str)
        self.assertEqual(adapter_package.__version__, exasol_version)

    def test_no_legacy_version_module(self):
        """The generated version.py module was removed in favour of package metadata."""
        with self.assertRaises(ModuleNotFoundError):
            importlib.import_module(LEGACY_VERSION_MODULE)

    def test_unknown_fallback_when_package_metadata_is_missing(self):
        """Uninstalled metadata falls back to "unknown" without touching the package."""
        version_module = importlib.import_module(VERSION_MODULE)

        with patch.object(
            version_module,
            "_distribution_version",
            side_effect=PackageNotFoundError(DISTRIBUTION_NAME),
        ):
            self.assertEqual(version_module._resolve_version(), UNKNOWN_VERSION)

        self.assertEqual(exasol_adapter.__version__, exasol_version)


if __name__ == "__main__":
    unittest.main()
