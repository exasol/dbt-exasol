"""pytest conftest to load base dbt project fixtures"""

import os

import pytest

from tests.support.env_file import load_env_file

# Load the repository .env, reporting any value an exported variable shadows so
# the effective test configuration cannot silently differ from the file.
load_env_file()

pytest_plugins = ["dbt.tests.fixtures.project"]


@pytest.fixture(scope="class")
def dbt_profile_target():
    """Fixture overwrite from dbt-core to configure profiles.yml

    Returns:
        dict: key values for profiles.yml
    """
    return {
        "type": "exasol",
        "threads": 8,
        "dsn": os.getenv("DBT_DSN", "localhost:8563"),
        "user": os.getenv("DBT_USER", "sys"),
        "pass": os.getenv("DBT_PASS", "exasol"),
        "dbname": "DB",
        "validate_server_certificate": False,
    }
