from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from awaitdecision_mcp.auth import write_token
from awaitdecision_mcp.config import Settings
from awaitdecision_mcp.main import create_app
from helpers import TEST_TOKEN

# The test client sends "Host: testserver"; the MCP tests send "Host: localhost:8077".


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Settings whose token file (with the test token) and database are in a temporary folder."""
    token_path = tmp_path / "mcp-token"
    write_token(token_path, TEST_TOKEN)
    return Settings(
        db_path=tmp_path / "questions.db",
        allowed_hosts=("testserver", "localhost"),
        token_path=token_path,
    )


@pytest.fixture
def client(settings: Settings) -> TestClient:
    with TestClient(create_app(settings, db_url="sqlite://")) as c:
        for name in ("Alpha", "Beta"):
            c.post("/api/projects", json={"name": name})
        yield c
