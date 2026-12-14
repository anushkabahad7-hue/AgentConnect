from sqlalchemy import create_engine, inspect, text
from fastapi.testclient import TestClient

from backend.migrations import apply_additive_migrations


def test_subscription_api_create_view_update_rename_and_remove(client):
	agent_response = client.post(
		"/agents",
		json={"name": "Payment agent", "company": "Example Co", "interests": ["payments"]},
	)
	assert agent_response.status_code == 201
	agent = agent_response.json()
	agent_id = agent["id"]
	assert agent["interests"] == ["payments"]
	assert agent["subscriptions"] == []

	created = client.post(
		f"/agents/{agent_id}/subscriptions",
		json={"topic": "Diwali offers"},
	)
	assert created.status_code == 200
	assert created.json()["subscriptions"] == ["Diwali offers"]

	duplicate = client.post(
		f"/agents/{agent_id}/subscriptions",
		json={"topic": "diwali offers"},
	)
	assert duplicate.status_code == 200
	assert duplicate.json()["subscriptions"] == ["Diwali offers"]
	assert client.get(f"/agents/{agent_id}").json()["interests"] == ["payments"]

	replaced = client.put(
		f"/agents/{agent_id}/subscriptions",
		json={"subscriptions": ["cashback", "UPI", "Cashback"]},
	)
	assert replaced.status_code == 200
	assert replaced.json()["subscriptions"] == ["cashback", "UPI"]

	renamed = client.patch(
		f"/agents/{agent_id}/subscriptions/cashback",
		json={"topic": "rewards"},
	)
	assert renamed.status_code == 200
	assert renamed.json()["subscriptions"] == ["rewards", "UPI"]

	removed = client.delete(f"/agents/{agent_id}/subscriptions/UPI")
	assert removed.status_code == 204
	assert client.get(f"/agents/{agent_id}/subscriptions").json() == {
		"agent_id": agent_id,
		"subscriptions": ["rewards"],
	}
	assert client.delete(f"/agents/{agent_id}/subscriptions/missing").status_code == 404


def test_additive_migration_keeps_legacy_agent_and_match_rows():
	test_engine = create_engine("sqlite://")
	with test_engine.begin() as connection:
		connection.exec_driver_sql(
			"CREATE TABLE agents (id INTEGER PRIMARY KEY, name TEXT NOT NULL, company TEXT NOT NULL, "
			"description TEXT NOT NULL, interests JSON NOT NULL, created_at DATETIME NOT NULL)"
		)
		connection.exec_driver_sql(
			"INSERT INTO agents (id, name, company, description, interests, created_at) "
			"VALUES (1, 'Legacy agent', 'Legacy Co', 'Original profile', '[\"payments\"]', '2026-01-01')"
		)
		connection.exec_driver_sql(
			"CREATE TABLE post_matches (id INTEGER PRIMARY KEY, agent_id INTEGER NOT NULL, post_id INTEGER NOT NULL, "
			"relevance_score FLOAT NOT NULL, is_relevant BOOLEAN NOT NULL, matched_interests JSON NOT NULL, "
			"explanation TEXT NOT NULL, created_at DATETIME NOT NULL)"
		)
		connection.exec_driver_sql(
			"INSERT INTO post_matches (id, agent_id, post_id, relevance_score, is_relevant, matched_interests, explanation, created_at) "
			"VALUES (1, 1, 9, 0.75, 1, '[\"payments\"]', 'Existing match explanation', '2026-01-01')"
		)

	apply_additive_migrations(test_engine)
	apply_additive_migrations(test_engine)

	inspector = inspect(test_engine)
	assert "subscriptions" in {column["name"] for column in inspector.get_columns("agents")}
	assert "matched_subscriptions" in {
		column["name"] for column in inspector.get_columns("post_matches")
	}
	with test_engine.connect() as connection:
		agent = connection.execute(
			text("SELECT name, interests, subscriptions FROM agents WHERE id = 1")
		).one()
		match = connection.execute(
			text("SELECT relevance_score, matched_interests, matched_subscriptions, explanation FROM post_matches WHERE id = 1")
		).one()

	assert agent.name == "Legacy agent"
	assert agent.interests == '["payments"]'
	assert agent.subscriptions == "[]"
	assert match.relevance_score == 0.75
	assert match.matched_interests == '["payments"]'
	assert match.matched_subscriptions == "[]"
	assert match.explanation == "Existing match explanation"
	test_engine.dispose()