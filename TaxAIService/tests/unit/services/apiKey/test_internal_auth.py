from unittest.mock import MagicMock, patch
import pytest
from fastapi.testclient import TestClient

from app.core.auth import INTERNAL_TOKEN_HEADER
from app.core.config import Settings
from app.infrastructure.database import get_db
from app.main import app, create_app


PROTECTED_GET_ENDPOINTS = [
    "/api/ai-keys",
    "/api/system-configs",
    "/api/prompt-templates",
    "/api/tax-rules",
    "/api/url-rules",
    "/api/tax-chat/sessions",
]

PROTECTED_POST_ENDPOINTS = [
    "/api/ocr/extract",
    "/api/incomes/ocr/extract",
    "/api/certificates/ocr/extract",
]


@pytest.fixture
def client():
    mock_db = MagicMock()
    mock_db.query.return_value.order_by.return_value.all.return_value = []
    mock_db.query.return_value.filter.return_value.order_by.return_value.all.return_value = []

    def override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_public_docs_and_openapi_are_disabled_by_default():
    assert Settings.model_fields["ENABLE_DOCS"].default is False
    default_client = TestClient(create_app(enable_docs=False))
    assert default_client.get("/docs").status_code == 404
    assert default_client.get("/redoc").status_code == 404
    assert default_client.get("/openapi.json").status_code == 404
    root_resp = default_client.get("/")
    assert root_resp.status_code == 200
    assert root_resp.json()["status"] == "ok"


@pytest.mark.parametrize("endpoint", PROTECTED_GET_ENDPOINTS)
def test_get_routes_fail_closed_when_secret_not_configured(client, endpoint):
    with patch("app.core.auth.settings.INTERNAL_API_SECRET", None):
        resp = client.get(endpoint, headers={INTERNAL_TOKEN_HEADER: "any-token"})
        assert resp.status_code == 503


@pytest.mark.parametrize("endpoint", PROTECTED_GET_ENDPOINTS)
def test_get_routes_reject_missing_header(client, endpoint):
    with patch("app.core.auth.settings.INTERNAL_API_SECRET", "super-secret-token"):
        resp = client.get(endpoint)
        assert resp.status_code == 401


@pytest.mark.parametrize("endpoint", PROTECTED_GET_ENDPOINTS)
def test_get_routes_reject_wrong_token(client, endpoint):
    with patch("app.core.auth.settings.INTERNAL_API_SECRET", "super-secret-token"):
        resp = client.get(endpoint, headers={INTERNAL_TOKEN_HEADER: "wrong-token"})
        assert resp.status_code == 401


@pytest.mark.parametrize("endpoint", PROTECTED_GET_ENDPOINTS)
def test_get_routes_allow_valid_token(client, endpoint):
    with patch("app.core.auth.settings.INTERNAL_API_SECRET", "super-secret-token"):
        resp = client.get(endpoint, headers={INTERNAL_TOKEN_HEADER: "super-secret-token"})
        assert resp.status_code == 200
        assert resp.json() == []


@pytest.mark.parametrize("endpoint", PROTECTED_POST_ENDPOINTS)
def test_ocr_post_routes_reject_without_valid_token(client, endpoint):
    with patch("app.core.auth.settings.INTERNAL_API_SECRET", "super-secret-token"):
        assert client.post(endpoint).status_code == 401
        assert client.post(endpoint, headers={INTERNAL_TOKEN_HEADER: "wrong"}).status_code == 401
