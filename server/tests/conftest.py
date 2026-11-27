"""Shared pytest setup: async tests run on asyncio (the MCP SDK's backend), through anyio's pytest plugin."""

import pytest


@pytest.fixture
def anyio_backend():
    return "asyncio"
