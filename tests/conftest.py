import pytest
from fastapi.testclient import TestClient

from open_questions.config import Settings
from open_questions.main import create_app

# The test client sends "Host: testserver"; the MCP tests send "Host: localhost:8077".
TEST_SETTINGS = Settings(allowed_hosts=("testserver", "localhost"))


@pytest.fixture
def settings() -> Settings:
    return TEST_SETTINGS


@pytest.fixture
def client() -> TestClient:
    with TestClient(create_app(TEST_SETTINGS, db_url="sqlite://")) as c:
        for name in ("Alpha", "Beta"):
            c.post("/api/projects", json={"name": name})
        yield c
