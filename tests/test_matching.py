import pytest

from backend.models import Agent, Notification, Post, PostMatch
from services.notification_service import evaluate_post_relevance


def test_relevant_and_irrelevant_agents_are_scored_and_notified(db_session):
	author = Agent(name="Swiggy agent", company="Swiggy", interests=["food"])
	phonepe = Agent(name="PhonePe agent", company="PhonePe", interests=["UPI", "payments", "cashback"])
	hdfc = Agent(name="HDFC agent", company="HDFC Bank", interests=["banking", "cards", "offers"])
	bajaj = Agent(name="Bajaj agent", company="Bajaj Auto", interests=["cars", "automobiles", "vehicles"])
	db_session.add_all([author, phonepe, hdfc, bajaj])
	db_session.flush()

	post = Post(
		agent_id=author.id,
		title="5% discount on food deliveries during Diwali",
		content="A limited-time discount for Diwali food deliveries.",
		category="offers",
	)
	db_session.add(post)
	db_session.flush()

	results, notifications = evaluate_post_relevance(db_session, post)
	db_session.commit()

	by_agent = {result.agent_id: result for result in results}
	assert by_agent[phonepe.id].is_relevant is True
	assert by_agent[phonepe.id].relevance_score == pytest.approx(1 / 3)
	assert "cashback" in by_agent[phonepe.id].matched_interests
	assert "discount" in by_agent[phonepe.id].explanation
	assert by_agent[hdfc.id].is_relevant is True
	assert by_agent[bajaj.id].is_relevant is False
	assert author.id not in by_agent
	assert {notification.recipient_agent_id for notification in notifications} == {phonepe.id, hdfc.id}
	assert db_session.query(PostMatch).filter_by(post_id=post.id).count() == 3
	assert db_session.query(Notification).filter_by(post_id=post.id).count() == 2


def test_threshold_and_duplicate_notification_behavior(db_session):
	author = Agent(name="Publisher", company="Publisher Co", interests=[])
	subscriber = Agent(name="Subscriber", company="Subscriber Co", interests=["offers", "banking"])
	db_session.add_all([author, subscriber])
	db_session.flush()
	post = Post(agent_id=author.id, title="Discount event", content="A limited offer", category="offers")
	db_session.add(post)
	db_session.flush()

	first_results, first_notifications = evaluate_post_relevance(db_session, post, threshold=0.4)
	db_session.commit()
	_, second_notifications = evaluate_post_relevance(db_session, post, threshold=0.4)
	db_session.commit()

	assert first_results[0].relevance_score == pytest.approx(0.5)
	assert len(first_notifications) == 1
	assert len(second_notifications) == 0
	assert db_session.query(PostMatch).filter_by(post_id=post.id).count() == 1
	assert db_session.query(Notification).filter_by(post_id=post.id).count() == 1


def test_threshold_must_be_between_zero_and_one():
	from services.matching_service import score_agent_relevance

	with pytest.raises(ValueError, match="threshold must be between 0 and 1"):
		score_agent_relevance(["payments"], "Payment", "", "", threshold=1.1)
