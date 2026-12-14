import pytest

from backend.models import Agent, Notification, Post, PostMatch
from services.notification_service import evaluate_post_relevance
from services.matching_service import score_agent_relevance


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
	assert by_agent[phonepe.id].relevance_score == pytest.approx(4 / 15)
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

	assert first_results[0].relevance_score == pytest.approx(0.475)
	assert len(first_notifications) == 1
	assert len(second_notifications) == 0
	assert db_session.query(PostMatch).filter_by(post_id=post.id).count() == 1
	assert db_session.query(Notification).filter_by(post_id=post.id).count() == 1


def test_threshold_must_be_between_zero_and_one():
	with pytest.raises(ValueError, match="threshold must be between 0 and 1"):
		score_agent_relevance(["payments"], "Payment", "", "", threshold=1.1)


def test_one_shared_word_does_not_match_a_multiword_interest():
	result = score_agent_relevance(["credit cards"], "Credit score update", "Credit score trends", "finance")

	assert result.is_relevant is False
	assert result.matched_interests == ()


def test_exact_multiword_interest_phrase_matches():
	result = score_agent_relevance(["credit cards"], "New credit card offers", "Partner credit cards are eligible", "offers")

	assert result.is_relevant is True
	assert result.matched_interests == ("credit cards",)
	assert "credit cards" in result.explanation


def test_description_keywords_contribute_at_lower_weight():
	without_description = score_agent_relevance([], "Payment service update", "", "technology")
	with_description = score_agent_relevance(
		[], "Payment service update", "", "technology", description="Supports UPI payment processing"
	)

	assert with_description.score > without_description.score
	assert 0 < with_description.score <= 0.2
	assert with_description.is_relevant is False
	assert with_description.matched_interests == ()
	assert "lower weight" in with_description.explanation


def test_subscriptions_match_secondary_to_interests_and_create_notification(db_session):
	author = Agent(name="Publisher", company="Publisher Co", interests=["food"])
	subscriber = Agent(
		name="Deals agent",
		company="Payments Co",
		interests=["banking", "cards"],
		subscriptions=["cashback"],
	)
	db_session.add_all([author, subscriber])
	db_session.flush()
	post = Post(
		agent_id=author.id,
		title="Diwali discount for customers",
		content="A limited-time discount is available.",
		category="offers",
	)
	db_session.add(post)
	db_session.flush()

	results, notifications = evaluate_post_relevance(db_session, post)
	db_session.commit()

	assert len(results) == 1
	assert results[0].is_relevant is True
	assert results[0].matched_interests == []
	assert results[0].matched_subscriptions == ["cashback"]
	assert "Subscription 'cashback'" in results[0].explanation
	assert len(notifications) == 1
	assert "cashback" in notifications[0].message

	_, duplicate_notifications = evaluate_post_relevance(db_session, post)
	db_session.commit()
	assert duplicate_notifications == []
	assert db_session.query(Notification).filter_by(post_id=post.id).count() == 1
