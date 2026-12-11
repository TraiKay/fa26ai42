from __future__ import annotations

from fastapi.testclient import TestClient


def test_openapi_contains_all_task_5_interfaces_and_bearer_security(
    client: TestClient,
) -> None:
    schema = client.get("/api/v1/openapi.json")
    assert schema.status_code == 200
    document = schema.json()
    required_paths = {
        "/api/v1/auth/token",
        "/api/v1/auth/me",
        "/api/v1/users",
        "/api/v1/users/{public_id}",
        "/api/v1/cameras",
        "/api/v1/cameras/{public_id}",
        "/api/v1/cameras/{camera_public_id}/rois",
        "/api/v1/rois/{public_id}",
        "/api/v1/events",
        "/api/v1/events/{event_id}",
        "/api/v1/events/{event_id}/transitions",
        "/api/v1/events/{event_id}/handling",
        "/api/v1/events/{event_id}/handling-transitions",
        "/api/v1/events/stream",
        "/api/v1/cameras/{camera_id}/live-frame",
        "/api/v1/cameras/{camera_id}/live-frame/image",
        "/api/v1/config-revisions",
        "/api/v1/alert-channels",
        "/api/v1/alert-channels/{public_id}",
        "/api/v1/alert-channels/{public_id}/test-send",
        "/api/v1/alert-channels/{public_id}/deliveries",
    }
    assert required_paths <= set(document["paths"])
    assert "HTTPBearer" in document["components"]["securitySchemes"]
    assert document["paths"]["/api/v1/cameras"]["post"]["security"] == [
        {"HTTPBearer": []}
    ]
    snapshot = document["paths"]["/api/v1/events/{event_id}/snapshot"]["get"]
    assert snapshot["security"] == [{"HTTPBearer": []}]
    assert "image/jpeg" in snapshot["responses"]["200"]["content"]
