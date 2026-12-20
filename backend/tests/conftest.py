import asyncio
import os
import sys

import pytest


def pytest_asyncio_loop_factories():
    if sys.platform == "win32":
        return {"selector": asyncio.SelectorEventLoop}
    return {"default": asyncio.new_event_loop}


@pytest.fixture
def database_url():
    value = os.environ.get("QP_TEST_DATABASE_URL")
    if not value:
        pytest.skip("QP_TEST_DATABASE_URL must point to the seeded PostgreSQL reader.")
    return value
