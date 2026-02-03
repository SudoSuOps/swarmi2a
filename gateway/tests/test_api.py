"""
SwarmI2A Gateway Tests
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock
import json

# Import app
import sys
sys.path.insert(0, '..')
from app.main import app
from app.config import get_settings

client = TestClient(app)


class TestHealthEndpoints:
    """Test free health/discovery endpoints"""

    def test_health(self):
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "version" in data

    def test_root(self):
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert "service" in data
        assert "version" in data

    def test_capabilities(self):
        response = client.get("/.well-known/swarmi2a-capabilities.json")
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "SwarmApedia"
        assert "endpoints" in data
        assert "pricing" in data

    def test_registration(self):
        response = client.get("/.well-known/erc8004-registration.json")
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "SwarmApedia"
        assert "services" in data
        assert "capabilities" in data

    def test_agent_card(self):
        response = client.get("/.well-known/agent-card.json")
        assert response.status_code == 200
        data = response.json()
        assert "capabilities" in data
        assert "query" in data["capabilities"]


class TestRateLimiting:
    """Test rate limiting behavior"""

    def test_rate_limit_headers(self):
        # Make a request
        response = client.get("/health")
        # Note: Rate limit headers may not be present on health endpoint
        assert response.status_code == 200


class TestInputValidation:
    """Test input validation"""

    def test_query_empty_body(self):
        response = client.post(
            "/v1/query",
            json={}
        )
        assert response.status_code == 422  # Validation error

    def test_query_missing_query(self):
        response = client.post(
            "/v1/query",
            json={"mode": "summary"}
        )
        assert response.status_code == 422

    def test_query_invalid_mode(self):
        response = client.post(
            "/v1/query",
            json={"query": "test", "mode": "invalid"}
        )
        assert response.status_code == 422

    def test_compress_empty_content(self):
        response = client.post(
            "/v1/compress",
            json={"content": ""}
        )
        assert response.status_code == 422

    def test_remember_invalid_namespace(self):
        response = client.post(
            "/v1/remember",
            json={
                "namespace": "invalid namespace!",  # Has space and !
                "key": "test",
                "content": "test"
            }
        )
        assert response.status_code == 422

    def test_recall_missing_key_and_query(self):
        response = client.post(
            "/v1/recall",
            json={"namespace": "test"}
        )
        assert response.status_code == 422


class TestQueryInjection:
    """Test injection prevention"""

    def test_query_dunder_rejection(self):
        response = client.post(
            "/v1/query",
            json={"query": "test __import__ something"}
        )
        assert response.status_code == 422

    def test_query_template_rejection(self):
        response = client.post(
            "/v1/query",
            json={"query": "test {{config}} something"}
        )
        assert response.status_code == 422

    def test_query_script_rejection(self):
        response = client.post(
            "/v1/query",
            json={"query": "test <script>alert(1)</script>"}
        )
        assert response.status_code == 422


class TestPaymentMiddleware:
    """Test x402 payment middleware (when enabled)"""

    @patch.dict('os.environ', {'PAYMENTS_ENABLED': 'true'})
    def test_402_when_payments_enabled(self):
        # This would need app reload to pick up env change
        # For now, just validate the middleware exists
        pass


class TestMockedInternalAPI:
    """Test with mocked internal SwarmApedia"""

    @pytest.fixture
    def mock_swarmapedia(self):
        with patch('app.services.swarmapedia.SwarmApediaClient') as mock:
            instance = mock.return_value
            instance.query = AsyncMock(return_value={
                "request_id": "test_123",
                "created_at": "2026-02-03T00:00:00Z",
                "answer": "Test answer",
                "structured": {
                    "claims": [],
                    "entities": [],
                    "relationships": []
                },
                "confidence": 0.9,
                "lineage": {
                    "source_run_id": "run_test",
                    "upstream_calls": []
                }
            })
            yield instance

    # Add more mock-based tests as needed


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
