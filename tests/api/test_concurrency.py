from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient


def test_concurrent_sessions_do_not_leak_safety_or_state(api_client: TestClient):
    cases = [
        ("العربية بتنتش وفي ريحة بنزين", True),
        ("زجاج الباب مش راضي يطلع", False),
        ("في دخان طالع من الكبوت", True),
        ("التكييف مش بيبرد", False),
        ("الفرامل مش بتمسك والدواسة بتنزل للآخر", True),
        ("البطارية نامت", False),
        ("في ريحة بنزين قوية حوالين العربية", True),
        ("في صوت تزييق من الفرامل", False),
    ]
    sessions = [
        api_client.post("/api/v1/sessions").json()["session_id"] for _ in cases
    ]

    def run(item: tuple[str, str, bool]):
        session_id, message, critical = item
        response = api_client.post(
            f"/api/v1/sessions/{session_id}/chat", json={"message": message}
        )
        return session_id, critical, response

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(
            executor.map(run, [(sid, message, critical) for sid, (message, critical) in zip(sessions, cases)])
        )

    for session_id, critical, response in results:
        assert response.status_code == 200
        payload = response.json()
        assert payload["session_id"] == session_id
        assert payload["safety"]["stop_driving"] is critical
        state = api_client.get(f"/api/v1/sessions/{session_id}/diagnostics/state").json()
        assert state["session_id"] == session_id
        assert state["turn"] == 1
        assert state["stop_driving"] is critical


def test_same_session_turns_are_serialized(api_client: TestClient, session_id: str):
    messages = ["العربية مش بتدور", "أيوه", "لأ", "مش عارف"]

    def send(message: str):
        return api_client.post(
            f"/api/v1/sessions/{session_id}/chat", json={"message": message}
        )

    with ThreadPoolExecutor(max_workers=4) as executor:
        responses = list(executor.map(send, messages))
    assert all(response.status_code == 200 for response in responses)
    turns = sorted(response.json()["turn"] for response in responses)
    assert turns == [1, 2, 3, 4]
    state = api_client.get(f"/api/v1/sessions/{session_id}/diagnostics/state").json()
    assert state["turn"] == 4
