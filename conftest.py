"""Shared test configuration: acceptance-test gate, pty gate, service fixtures."""

import os
import sys

import pytest

DEFAULT_PG_DSN = "postgresql://devrun:devrun@localhost:5432/devrun"
DEFAULT_REDIS_URL = "redis://localhost:6379/0"

MARKERS = {
    "acc": "acceptance test: needs Postgres/Redis and DEVRUN_ACC=1",
    "pty": "spawns a pseudo-terminal; POSIX only",
}


def pytest_configure(config):
    for name, help_text in MARKERS.items():
        config.addinivalue_line("markers", f"{name}: {help_text}")


def pytest_collection_modifyitems(config, items):
    acc_enabled = os.environ.get("DEVRUN_ACC") == "1"
    skip_acc = pytest.mark.skip(reason="acceptance test: set DEVRUN_ACC=1 and start services")
    skip_pty = pytest.mark.skip(reason="pty tests need a POSIX platform")
    for item in items:
        if "acc" in item.keywords and not acc_enabled:
            item.add_marker(skip_acc)
        if "pty" in item.keywords and sys.platform == "win32":
            item.add_marker(skip_pty)


@pytest.fixture
def pg_dsn() -> str:
    return os.environ.get("DEVRUN_TEST_PG_DSN", DEFAULT_PG_DSN)


@pytest.fixture
def redis_url() -> str:
    return os.environ.get("DEVRUN_TEST_REDIS_URL", DEFAULT_REDIS_URL)
