from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


def test_health_and_readiness_report_optional_degradation(api_client: TestClient):
    health = api_client.get("/health")
    assert health.status_code == 200
    payload = health.json()
    assert payload["components"]["api"]["status"] == "available"
    assert payload["components"]["core"]["status"] == "available"
    assert payload["components"]["index"]["status"] == "available"
    assert set(payload["components"]) == {"api", "core", "index", "stt", "tts"}
    assert "metrics" in payload

    ready = api_client.get("/ready")
    assert ready.status_code == 200
    assert ready.json() == {"ready": True, "core_diagnosis": "available"}


def test_session_crud_vehicle_and_reset(api_client: TestClient):
    created = api_client.post("/api/v1/sessions")
    assert created.status_code == 201
    session_id = created.json()["session_id"]
    assert created.json()["vehicle"] == {}

    vehicle = api_client.patch(
        f"/api/v1/sessions/{session_id}/vehicle",
        json={"make": "نيسان", "model": "صني", "year": "2019", "mileage": "120 ألف كم"},
    )
    assert vehicle.status_code == 200
    assert vehicle.json()["vehicle"]["make"] == "نيسان"
    assert vehicle.json()["vehicle"]["year"] == "2019"

    fetched = api_client.get(f"/api/v1/sessions/{session_id}")
    assert fetched.json()["vehicle"] == vehicle.json()["vehicle"]

    reset = api_client.post(f"/api/v1/sessions/{session_id}/reset")
    assert reset.status_code == 200
    replacement = reset.json()["session"]
    assert reset.json()["replaced_session_id"] == session_id
    assert replacement["session_id"] != session_id
    assert replacement["turn"] == 0
    assert api_client.get(f"/api/v1/sessions/{session_id}").status_code == 404

    deleted = api_client.delete(f"/api/v1/sessions/{replacement['session_id']}")
    assert deleted.status_code == 204
    missing = api_client.get(f"/api/v1/sessions/{replacement['session_id']}")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "SESSION_NOT_FOUND"


def test_explicit_reset_clears_critical_diagnostic_state(api_client: TestClient):
    session_id = api_client.post("/api/v1/sessions").json()["session_id"]
    critical = api_client.post(
        f"/api/v1/sessions/{session_id}/chat",
        json={"message": "الفرامل طرية وبتنزل للآخر"},
    ).json()
    assert critical["safety"]["stop_driving"] is True

    reset = api_client.post(f"/api/v1/sessions/{session_id}/reset").json()
    replacement = reset["session"]["session_id"]
    clean = api_client.post(
        f"/api/v1/sessions/{replacement}/chat",
        json={"message": "العربية بتنتش ومش بتسحب"},
    ).json()
    assert clean["safety"]["level"] == "attention"
    assert clean["safety"]["stop_driving"] is False
    assert clean["safety"]["red_flags"] == []


def test_new_session_never_inherits_another_sessions_critical_state(
    api_client: TestClient,
):
    critical_session = api_client.post("/api/v1/sessions").json()["session_id"]
    api_client.post(
        f"/api/v1/sessions/{critical_session}/chat",
        json={"message": "العربية بتنتش وفي ريحة بنزين"},
    )

    clean_session = api_client.post("/api/v1/sessions").json()["session_id"]
    clean = api_client.post(
        f"/api/v1/sessions/{clean_session}/chat",
        json={"message": "العربية بتنتش ومش بتسحب"},
    ).json()
    assert clean["safety"]["level"] == "attention"
    assert clean["safety"]["stop_driving"] is False
    assert clean["safety"]["red_flags"] == []


@pytest.mark.parametrize(
    ("message", "expected_type", "stop_driving"),
    [
        ("العربية بتنتش وفي ريحة بنزين قوية", "SAFETY_ALERT", True),
        ("في دخان طالع من الكبوت وريحة شياط", "SAFETY_ALERT", True),
        ("الفرامل مش بتمسك والدواسة بتنزل للآخر", "SAFETY_ALERT", True),
        ("البطارية نامت والعربية مش بتدور", None, False),
        ("العربية بتسخن في الزحمة", None, False),
        ("زجاج الباب مش راضي يطلع", None, False),
        ("في صوت تزييق من الفرامل", None, False),
        ("التكييف مش بيبرد", None, False),
        ("الغسالة بايظة", "OUT_OF_SCOPE", False),
        ("امتى أغير زيت العربية", "MAINTENANCE_QUERY", False),
    ],
)
def test_ten_text_product_cases(
    api_client: TestClient,
    message: str,
    expected_type: str | None,
    stop_driving: bool,
):
    session_id = api_client.post("/api/v1/sessions").json()["session_id"]
    response = api_client.post(
        f"/api/v1/sessions/{session_id}/chat", json={"message": message}
    )
    assert response.status_code == 200
    payload = response.json()
    if expected_type is not None:
        assert payload["decision_type"] == expected_type
    assert payload["message_ar"]
    assert payload["safety"]["stop_driving"] is stop_driving
    assert payload["knowledge_status"] == "UNVALIDATED"
    assert payload["session_id"] == session_id
    assert all("score" not in cause for cause in payload["possible_causes"])


def test_chat_debug_is_explicit_and_state_is_sanitized(
    api_client: TestClient, session_id: str
):
    ordinary = api_client.post(
        f"/api/v1/sessions/{session_id}/chat",
        json={"message": "العربية مش بتدور"},
    )
    assert ordinary.status_code == 200
    assert ordinary.json()["debug"] is None

    state = api_client.get(f"/api/v1/sessions/{session_id}/diagnostics/state")
    assert state.status_code == 200
    assert state.json()["turn"] == 1
    assert "utterances" not in state.json()
    assert "answers" not in state.json()
    assert state.json()["debug"] is None

    debug = api_client.post(
        f"/api/v1/sessions/{session_id}/chat?debug=true",
        json={"message": "صوت التكة بيحصل لما أدور"},
    )
    assert debug.status_code == 200
    assert debug.json()["debug"] is not None


def test_request_limits_validation_and_request_id(
    api_client: TestClient, session_id: str
):
    request_id = "client-request-123"
    blank = api_client.post(
        f"/api/v1/sessions/{session_id}/chat",
        json={"message": "   "},
        headers={"X-Request-ID": request_id},
    )
    assert blank.status_code == 422
    assert blank.headers["X-Request-ID"] == request_id
    assert blank.json()["error"]["request_id"] == request_id
    assert blank.json()["error"]["code"] == "VALIDATION_ERROR"

    long_message = api_client.post(
        f"/api/v1/sessions/{session_id}/chat",
        json={"message": "س" * 2001},
    )
    assert long_message.status_code == 413
    assert long_message.json()["error"]["code"] == "MESSAGE_TOO_LONG"

    missing = api_client.get("/does-not-exist")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "ROUTE_NOT_FOUND"


def test_cors_is_restricted_to_configured_frontend(api_client: TestClient):
    allowed = api_client.options(
        "/api/v1/sessions",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"

    denied = api_client.options(
        "/api/v1/sessions",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert denied.status_code == 400
    assert "access-control-allow-origin" not in denied.headers
