from sqlalchemy import create_engine, inspect, text

from backend.migrations import apply_additive_migrations


def create_matched_post(client):
    publisher = client.post(
        "/agents",
        json={"name": "Publisher", "company": "Publisher Co", "interests": ["publishing"]},
    ).json()
    evaluator = client.post(
        "/agents",
        json={"name": "Payment agent", "company": "Payments Co", "interests": ["payments"]},
    ).json()
    other_agent = client.post(
        "/agents",
        json={"name": "Other agent", "company": "Other Co", "interests": ["unrelated"]},
    ).json()
    post = client.post(
        "/posts",
        json={
            "agent_id": publisher["id"],
            "title": "Payment network update",
            "content": "Payments are available for this service.",
            "category": "payments",
        },
    ).json()
    matches = client.get(f"/posts/{post['id']}/matches").json()
    match = next(item for item in matches if item["agent_id"] == evaluator["id"])
    return post, evaluator, other_agent, match


def test_match_feedback_can_be_submitted_and_retrieved_without_changing_scores_or_notifications(client):
    post, evaluator, _, match = create_matched_post(client)
    scores_before = client.get(f"/posts/{post['id']}/matches").json()
    notifications_before = client.get(f"/agents/{evaluator['id']}/notifications").json()

    submitted = client.post(
        f"/posts/{post['id']}/matches/{match['id']}/feedback",
        json={"agent_id": evaluator["id"], "value": "relevant"},
    )
    assert submitted.status_code == 201
    feedback = submitted.json()
    assert feedback["match_id"] == match["id"]
    assert feedback["agent_id"] == evaluator["id"]
    assert feedback["value"] == "relevant"

    retrieved = client.get(f"/posts/{post['id']}/matches/{match['id']}/feedback")
    assert retrieved.status_code == 200
    assert [item["value"] for item in retrieved.json()] == ["relevant"]

    duplicate = client.post(
        f"/posts/{post['id']}/matches/{match['id']}/feedback",
        json={"agent_id": evaluator["id"], "value": "not_relevant"},
    )
    assert duplicate.status_code == 409

    scores_after = client.get(f"/posts/{post['id']}/matches").json()
    notifications_after = client.get(f"/agents/{evaluator['id']}/notifications").json()
    assert [(item["id"], item["relevance_score"]) for item in scores_after] == [
        (item["id"], item["relevance_score"]) for item in scores_before
    ]
    assert len(notifications_after) == len(notifications_before)


def test_match_feedback_validates_value_owner_and_match_path(client):
    post, evaluator, other_agent, match = create_matched_post(client)
    feedback_path = f"/posts/{post['id']}/matches/{match['id']}/feedback"

    invalid_value = client.post(
        feedback_path,
        json={"agent_id": evaluator["id"], "value": "maybe"},
    )
    assert invalid_value.status_code == 422

    invalid_agent = client.post(
        feedback_path,
        json={"agent_id": 0, "value": "relevant"},
    )
    assert invalid_agent.status_code == 422

    wrong_owner = client.post(
        feedback_path,
        json={"agent_id": other_agent["id"], "value": "not_relevant"},
    )
    assert wrong_owner.status_code == 403

    wrong_post = client.get(f"/posts/999/matches/{match['id']}/feedback")
    assert wrong_post.status_code == 404

    accepted_not_relevant = client.post(
        feedback_path,
        json={"agent_id": evaluator["id"], "value": "not_relevant"},
    )
    assert accepted_not_relevant.status_code == 201
    assert accepted_not_relevant.json()["value"] == "not_relevant"


def test_feedback_migration_adds_table_and_keeps_existing_rows():
    test_engine = create_engine("sqlite://")
    with test_engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE agents (id INTEGER PRIMARY KEY, name TEXT NOT NULL, company TEXT NOT NULL)"
        )
        connection.exec_driver_sql("INSERT INTO agents (id, name, company) VALUES (7, 'Existing', 'Company')")
        connection.exec_driver_sql(
            "CREATE TABLE post_matches (id INTEGER PRIMARY KEY, agent_id INTEGER NOT NULL, post_id INTEGER NOT NULL)"
        )
        connection.exec_driver_sql("INSERT INTO post_matches (id, agent_id, post_id) VALUES (4, 7, 12)")

    apply_additive_migrations(test_engine)
    apply_additive_migrations(test_engine)

    assert inspect(test_engine).has_table("match_feedback")
    with test_engine.connect() as connection:
        assert connection.execute(text("SELECT id, name FROM agents")).all() == [(7, "Existing")]
        assert connection.execute(text("SELECT id, agent_id, post_id FROM post_matches")).all() == [(4, 7, 12)]
        assert connection.scalar(text("SELECT count(*) FROM match_feedback")) == 0
    test_engine.dispose()
