"""Tests for AI task scoring. Gemini is always faked, so no key or internet is needed."""

import pytest
import requests

import points


@pytest.fixture(autouse=True)
def fresh_cache(monkeypatch):
    monkeypatch.setattr(points.time, "sleep", lambda seconds: None)
    points._cache.clear()
    yield
    points._cache.clear()


class FakeResponse:
    def __init__(self, text, status=200):
        self.status_code = status
        self._text = text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(response=self)

    def json(self):
        return {"candidates": [{"content": {"parts": [{"text": self._text}]}}]}


def fake_gemini(monkeypatch, reply, status=200):
    """Make requests.post return `reply`, and record each call."""
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        if isinstance(reply, Exception):
            raise reply
        return FakeResponse(reply, status)

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(points.requests, "post", fake_post)
    return calls


# --- points.py on its own ---

def test_clamp_rounds_to_steps_of_five_and_stays_in_range():
    assert points.clamp_points(22) == 20
    assert points.clamp_points(23) == 25
    assert points.clamp_points(0) == 5
    assert points.clamp_points(400) == 50


def test_parse_points_reads_json_or_a_bare_number():
    assert points.parse_points('{"points": 30}') == 30
    assert points.parse_points("I'd say 15 points") == 15
    assert points.parse_points("no idea") is None


def test_no_api_key_uses_default(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert points.estimate_points("Write research paper") == points.DEFAULT_POINTS


def test_uses_gemini_answer(monkeypatch):
    calls = fake_gemini(monkeypatch, '{"points": 45}')
    assert points.estimate_points("Study for calculus final") == 45
    url, kwargs = calls[0]
    assert "generateContent" in url
    assert kwargs["headers"]["x-goog-api-key"] == "test-key"
    assert "Study for calculus final" in kwargs["json"]["contents"][0]["parts"][0]["text"]


def test_out_of_range_answer_is_clamped(monkeypatch):
    fake_gemini(monkeypatch, '{"points": 9000}')
    assert points.estimate_points("Do everything") == 50


def test_same_title_is_only_scored_once(monkeypatch):
    calls = fake_gemini(monkeypatch, '{"points": 20}')
    assert points.estimate_points("Problem set 4") == 20
    assert points.estimate_points("  problem SET 4 ") == 20
    assert len(calls) == 1


@pytest.mark.parametrize("reply, status", [
    (requests.Timeout(), 200),
    (requests.ConnectionError(), 200),
    ("quota exceeded", 429),
    ("not json and no number", 200),
])
def test_gemini_problems_fall_back_to_default(monkeypatch, reply, status):
    fake_gemini(monkeypatch, reply, status)
    assert points.estimate_points("Laundry") == points.DEFAULT_POINTS


def test_busy_server_is_retried_once(monkeypatch):
    replies = [FakeResponse("busy", 503), FakeResponse('{"points": 30}')]
    calls = []

    def fake_post(url, **kwargs):
        calls.append(url)
        return replies.pop(0)

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(points.requests, "post", fake_post)
    assert points.estimate_points("Problem set 5") == 30
    assert len(calls) == 2


def test_model_can_be_changed(monkeypatch):
    calls = fake_gemini(monkeypatch, '{"points": 15}')
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test-model")
    points.estimate_points("Laundry")
    assert "models/gemini-test-model:generateContent" in calls[0][0]


def test_failed_scores_are_not_cached(monkeypatch):
    fake_gemini(monkeypatch, requests.Timeout())
    assert points.estimate_points("Laundry") == points.DEFAULT_POINTS
    fake_gemini(monkeypatch, '{"points": 15}')
    assert points.estimate_points("Laundry") == 15


# --- tasks get points through the API ---

def use_scores(client, scores):
    """Fake estimator: look up each title in `scores`."""
    client.application.config["POINTS_ESTIMATOR"] = lambda title: scores[title]


def create_task_session(client):
    user = client.post("/api/auth/signup", json={
        "username": "points_user",
        "email": "points@example.com",
        "password": "securepass1",
    }).get_json()
    return {"Authorization": f"Bearer {user['token']}"}, user["user"]["id"]


def test_new_task_gets_ai_points(client):
    use_scores(client, {"Write lab report": 35})
    headers, _ = create_task_session(client)
    res = client.post("/tasks", json={"title": "Write lab report"}, headers=headers)
    assert res.status_code == 201
    assert res.get_json()["points"] == 35
    assert client.get("/tasks", headers=headers).get_json()[0]["points"] == 35


def test_old_tasks_without_points_show_default(client):
    headers, user_id = create_task_session(client)
    client.application.config["DB"].tasks.insert_one({
        "title": "Old task",
        "completed": False,
        "owner_id": user_id,
    })
    assert client.get("/tasks", headers=headers).get_json()[0]["points"] == points.DEFAULT_POINTS


def test_renaming_an_open_task_rescores_it(client):
    use_scores(client, {"Email": 5, "Write thesis chapter": 45})
    headers, _ = create_task_session(client)
    task = client.post("/tasks", json={"title": "Email"}, headers=headers).get_json()
    res = client.patch(
        f"/tasks/{task['id']}",
        json={"title": "Write thesis chapter"},
        headers=headers,
    )
    assert res.get_json()["points"] == 45


def test_renaming_a_done_task_keeps_its_points(client):
    use_scores(client, {"Email": 5, "Write thesis chapter": 45})
    headers, _ = create_task_session(client)
    task = client.post("/tasks", json={"title": "Email"}, headers=headers).get_json()
    client.patch(f"/tasks/{task['id']}", json={"completed": True}, headers=headers)
    res = client.patch(
        f"/tasks/{task['id']}",
        json={"title": "Write thesis chapter"},
        headers=headers,
    )
    assert res.get_json()["points"] == 5


def test_client_cannot_choose_points(client):
    use_scores(client, {"Nap": 5})
    headers, _ = create_task_session(client)
    res = client.post("/tasks", json={"title": "Nap", "points": 50}, headers=headers)
    assert res.get_json()["points"] == 5


def test_project_tasks_get_ai_points(client):
    leader = client.post("/api/auth/signup", json={
        "username": "leader_user", "email": "leader@example.com",
        "password": "securepass1", "role": "project_leader",
    }).get_json()
    headers = {"Authorization": f"Bearer {leader['token']}"}
    project = client.post("/api/projects", json={
        "title": "Launch", "description": "", "start_date": "2026-01-10", "due_date": "2026-02-10",
    }, headers=headers).get_json()

    use_scores(client, {"Build landing page": 40, "Fix typo": 5})
    task = client.post(f"/api/projects/{project['id']}/tasks",
                       json={"title": "Build landing page"}, headers=headers).get_json()
    assert task["points"] == 40

    renamed = client.patch(f"/api/projects/{project['id']}/tasks/{task['id']}",
                           json={"title": "Fix typo"}, headers=headers).get_json()
    assert renamed["points"] == 5

    listed = client.get("/api/projects", headers=headers).get_json()
    assert listed[0]["tasks"][0]["points"] == 5
