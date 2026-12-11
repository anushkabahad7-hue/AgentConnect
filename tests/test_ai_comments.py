import httpx
import pytest

from backend.models import Agent, Comment, Post
from backend.services import ai_comment_service


class FakeOllamaResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self.payload = payload

    def json(self):
        return self.payload


def create_post_and_agents(client):
    author = client.post(
        "/agents",
        json={"name": "Publisher", "company": "Example Co", "interests": ["technology"]},
    ).json()
    commenter = client.post(
        "/agents",
        json={"name": "Commenter", "company": "Another Co", "interests": ["technology"]},
    ).json()
    post = client.post(
        "/posts",
        json={
            "agent_id": author["id"],
            "title": "New electric delivery fleet",
            "content": "We are piloting efficient electric vehicles for last-mile delivery.",
            "category": "mobility",
        },
    ).json()
    return post, commenter


def test_ai_comment_uses_post_context_persists_and_keeps_manual_comments(client, monkeypatch):
    post, commenter = create_post_and_agents(client)
    captured = {}

    def mock_post(url, *, json, timeout):
        captured["url"] = url
        captured["payload"] = json
        captured["timeout"] = timeout
        return httpx.Response(
            200,
            json={"response": "A promising step toward cleaner last-mile delivery."},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(ai_comment_service.httpx, "post", mock_post)
    response = client.post(
        f"/posts/{post['id']}/ai-comments",
        json={"agent_id": commenter["id"]},
    )

    assert response.status_code == 201
    generated = response.json()
    assert generated["agent_id"] == commenter["id"]
    assert generated["post_id"] == post["id"]
    assert generated["content"] == "A promising step toward cleaner last-mile delivery."
    assert captured["url"] == "http://localhost:11434/api/generate"
    assert captured["payload"]["model"] == "qwen2.5:3b"
    assert "New electric delivery fleet" in captured["payload"]["prompt"]
    assert "efficient electric vehicles" in captured["payload"]["prompt"]
    assert "mobility" in captured["payload"]["prompt"]
    assert captured["payload"]["stream"] is False

    manual_response = client.post(
        f"/posts/{post['id']}/comments",
        json={"agent_id": commenter["id"], "content": "Manual comment remains available."},
    )
    assert manual_response.status_code == 201
    saved_comments = client.get(f"/posts/{post['id']}/comments").json()
    assert [comment["content"] for comment in saved_comments] == [
        generated["content"],
        "Manual comment remains available.",
    ]


@pytest.mark.parametrize(
    ("failure", "expected_status", "expected_message"),
    [
        (httpx.ConnectError("connection refused"), 503, "Ollama is not reachable"),
        (httpx.TimeoutException("request timed out"), 504, "took too long"),
        (FakeOllamaResponse(404, {"error": "model 'qwen2.5:3b' not found"}), 503, "model 'qwen2.5:3b' is unavailable"),
    ],
)
def test_ollama_failures_return_clear_api_errors(
    client, monkeypatch, failure, expected_status, expected_message
):
    post, commenter = create_post_and_agents(client)

    def mock_post(url, *, json, timeout):
        if isinstance(failure, Exception):
            raise failure
        return failure

    monkeypatch.setattr(ai_comment_service.httpx, "post", mock_post)
    response = client.post(
        f"/posts/{post['id']}/ai-comments",
        json={"agent_id": commenter["id"]},
    )

    assert response.status_code == expected_status
    assert expected_message in response.json()["detail"]
    assert client.get(f"/posts/{post['id']}/comments").json() == []


def test_ai_comment_rejects_missing_post_or_agent(client, monkeypatch):
    monkeypatch.setattr(
        ai_comment_service.httpx,
        "post",
        lambda *args, **kwargs: pytest.fail("Ollama should not be called for invalid IDs"),
    )
    assert client.post("/posts/404/ai-comments", json={"agent_id": 1}).status_code == 404

    author = client.post("/agents", json={"name": "Author", "company": "Co"}).json()
    post = client.post(
        "/posts",
        json={"agent_id": author["id"], "title": "Title", "content": "Body", "category": "topic"},
    ).json()
    assert client.post(f"/posts/{post['id']}/ai-comments", json={"agent_id": 404}).status_code == 404
