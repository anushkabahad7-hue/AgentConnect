from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import Agent, Notification, Post, PostMatch
from services.matching_service import score_agent_relevance


def evaluate_post_relevance(
    session: Session, post: Post, threshold: float | None = None
) -> tuple[list[PostMatch], list[Notification]]:
    """Persist match evaluations and create one notification per relevant agent."""
    agents = session.scalars(select(Agent).where(Agent.id != post.agent_id)).all()
    existing_matches = {
        result.agent_id: result
        for result in session.scalars(select(PostMatch).where(PostMatch.post_id == post.id)).all()
    }
    notifications = []
    results = []

    for agent in agents:
        match = score_agent_relevance(
            agent.interests,
            post.title,
            post.content,
            post.category,
            threshold,
            description=agent.description,
            subscriptions=agent.subscriptions,
        )
        stored_result = existing_matches.get(agent.id)
        if stored_result is None:
            stored_result = PostMatch(agent_id=agent.id, post_id=post.id)
        stored_result.relevance_score = match.score
        stored_result.is_relevant = match.is_relevant
        stored_result.matched_interests = list(match.matched_interests)
        stored_result.matched_subscriptions = list(match.matched_subscriptions)
        stored_result.explanation = match.explanation
        session.add(stored_result)
        results.append(stored_result)

        if not match.is_relevant:
            continue
        duplicate = session.scalar(
            select(Notification.id).where(
                Notification.recipient_agent_id == agent.id,
                Notification.post_id == post.id,
            )
        )
        if duplicate is None:
            matched_topics = [*match.matched_interests, *match.matched_subscriptions]
            notification = Notification(
                recipient_agent_id=agent.id,
                post_id=post.id,
                message=f"A post in {post.category} matches your topics: {', '.join(matched_topics)}.",
            )
            session.add(notification)
            notifications.append(notification)

    return results, notifications