from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_db
from .models import Agent, Comment, MatchFeedback, Notification, Post, PostMatch
from .schemas import (
	AICommentCreate,
	AgentSubscriptionsRead,
	AgentCreate,
	AgentRead,
	AgentUpdate,
	CommentCreate,
	CommentRead,
	MatchResultRead,
	MatchFeedbackCreate,
	MatchFeedbackRead,
	NotificationRead,
	PostCreate,
	PostRead,
	TopicSubscriptionCreate,
	TopicSubscriptionsReplace,
)
from .services.ai_comment_service import (
	OllamaGenerationError,
	OllamaModelUnavailable,
	OllamaTimeout,
	OllamaUnavailable,
	generate_ai_comment,
)
from services.notification_service import evaluate_post_relevance


agent_router = APIRouter(prefix="/agents", tags=["agents"])
post_router = APIRouter(prefix="/posts", tags=["posts"])
comment_router = APIRouter(tags=["comments"])
notification_router = APIRouter(tags=["notifications"])


@agent_router.post("", response_model=AgentRead, status_code=status.HTTP_201_CREATED)
def register_agent(payload: AgentCreate, session: Session = Depends(get_db)):
	agent = Agent(**payload.model_dump())
	session.add(agent)
	session.commit()
	session.refresh(agent)
	return agent


@agent_router.get("", response_model=list[AgentRead])
def get_agents(
	limit: int = Query(default=100, ge=1, le=500),
	offset: int = Query(default=0, ge=0),
	session: Session = Depends(get_db),
):
	return session.scalars(select(Agent).order_by(Agent.id).offset(offset).limit(limit)).all()


@agent_router.get("/{agent_id}", response_model=AgentRead)
def get_agent(agent_id: int, session: Session = Depends(get_db)):
	agent = session.get(Agent, agent_id)
	if agent is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
	return agent


@agent_router.put("/{agent_id}", response_model=AgentRead)
@agent_router.patch("/{agent_id}", response_model=AgentRead)
def update_agent(agent_id: int, payload: AgentUpdate, session: Session = Depends(get_db)):
	agent = session.get(Agent, agent_id)
	if agent is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
	for field, value in payload.model_dump(exclude_unset=True, exclude_none=True).items():
		setattr(agent, field, value)
	session.commit()
	session.refresh(agent)
	return agent


@agent_router.get("/{agent_id}/subscriptions", response_model=AgentSubscriptionsRead)
def get_agent_subscriptions(agent_id: int, session: Session = Depends(get_db)):
	agent = session.get(Agent, agent_id)
	if agent is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
	return AgentSubscriptionsRead(agent_id=agent.id, subscriptions=agent.subscriptions)


@agent_router.post("/{agent_id}/subscriptions", response_model=AgentSubscriptionsRead)
def add_agent_subscription(
	agent_id: int,
	payload: TopicSubscriptionCreate,
	session: Session = Depends(get_db),
):
	agent = session.get(Agent, agent_id)
	if agent is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
	if not any(topic.casefold() == payload.topic.casefold() for topic in agent.subscriptions):
		agent.subscriptions = [*agent.subscriptions, payload.topic]
		session.commit()
		session.refresh(agent)
	return AgentSubscriptionsRead(agent_id=agent.id, subscriptions=agent.subscriptions)


@agent_router.put("/{agent_id}/subscriptions", response_model=AgentSubscriptionsRead)
def replace_agent_subscriptions(
	agent_id: int,
	payload: TopicSubscriptionsReplace,
	session: Session = Depends(get_db),
):
	agent = session.get(Agent, agent_id)
	if agent is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
	agent.subscriptions = payload.subscriptions
	session.commit()
	session.refresh(agent)
	return AgentSubscriptionsRead(agent_id=agent.id, subscriptions=agent.subscriptions)


@agent_router.patch("/{agent_id}/subscriptions/{topic}", response_model=AgentSubscriptionsRead)
def rename_agent_subscription(
	agent_id: int,
	topic: str,
	payload: TopicSubscriptionCreate,
	session: Session = Depends(get_db),
):
	agent = session.get(Agent, agent_id)
	if agent is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
	index = next(
		(position for position, existing in enumerate(agent.subscriptions) if existing.casefold() == topic.casefold()),
		None,
	)
	if index is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
	if any(
		position != index and existing.casefold() == payload.topic.casefold()
		for position, existing in enumerate(agent.subscriptions)
	):
		raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Subscription already exists")
	subscriptions = list(agent.subscriptions)
	subscriptions[index] = payload.topic
	agent.subscriptions = subscriptions
	session.commit()
	session.refresh(agent)
	return AgentSubscriptionsRead(agent_id=agent.id, subscriptions=agent.subscriptions)


@agent_router.delete("/{agent_id}/subscriptions/{topic}", status_code=status.HTTP_204_NO_CONTENT)
def remove_agent_subscription(agent_id: int, topic: str, session: Session = Depends(get_db)):
	agent = session.get(Agent, agent_id)
	if agent is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
	subscriptions = [value for value in agent.subscriptions if value.casefold() != topic.casefold()]
	if len(subscriptions) == len(agent.subscriptions):
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
	agent.subscriptions = subscriptions
	session.commit()
	return None


@post_router.post("", response_model=PostRead, status_code=status.HTTP_201_CREATED)
def create_post(payload: PostCreate, session: Session = Depends(get_db)):
	if session.get(Agent, payload.agent_id) is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Author agent not found")
	post = Post(**payload.model_dump())
	session.add(post)
	session.flush()
	evaluate_post_relevance(session, post)
	session.commit()
	session.refresh(post)
	return post


@post_router.get("", response_model=list[PostRead])
def get_posts(
	limit: int = Query(default=100, ge=1, le=500),
	offset: int = Query(default=0, ge=0),
	session: Session = Depends(get_db),
):
	return session.scalars(
		select(Post).order_by(Post.created_at.desc(), Post.id.desc()).offset(offset).limit(limit)
	).all()


@post_router.get("/{post_id}/matches", response_model=list[MatchResultRead])
def get_post_matches(post_id: int, session: Session = Depends(get_db)):
	if session.get(Post, post_id) is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
	return session.scalars(
		select(PostMatch)
		.where(PostMatch.post_id == post_id)
		.order_by(PostMatch.relevance_score.desc(), PostMatch.agent_id)
	).all()


@post_router.get(
	"/{post_id}/matches/{match_id}/feedback",
	response_model=list[MatchFeedbackRead],
)
def get_match_feedback(post_id: int, match_id: int, session: Session = Depends(get_db)):
	match = session.scalar(
		select(PostMatch).where(PostMatch.id == match_id, PostMatch.post_id == post_id)
	)
	if match is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Relevance match not found")
	return session.scalars(
		select(MatchFeedback)
		.where(MatchFeedback.match_id == match.id)
		.order_by(MatchFeedback.created_at, MatchFeedback.id)
	).all()


@post_router.post(
	"/{post_id}/matches/{match_id}/feedback",
	response_model=MatchFeedbackRead,
	status_code=status.HTTP_201_CREATED,
)
def submit_match_feedback(
	post_id: int,
	match_id: int,
	payload: MatchFeedbackCreate,
	session: Session = Depends(get_db),
):
	match = session.scalar(
		select(PostMatch).where(PostMatch.id == match_id, PostMatch.post_id == post_id)
	)
	if match is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Relevance match not found")
	if session.get(Agent, payload.agent_id) is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
	if match.agent_id != payload.agent_id:
		raise HTTPException(
			status_code=status.HTTP_403_FORBIDDEN,
			detail="Only the agent evaluated by this match can provide feedback",
		)
	existing = session.scalar(
		select(MatchFeedback.id).where(
			MatchFeedback.match_id == match.id,
			MatchFeedback.agent_id == payload.agent_id,
		)
	)
	if existing is not None:
		raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Feedback already submitted for this match")

	feedback = MatchFeedback(
		match_id=match.id,
		agent_id=payload.agent_id,
		value=payload.value,
	)
	session.add(feedback)
	try:
		session.commit()
	except IntegrityError as error:
		session.rollback()
		raise HTTPException(
			status_code=status.HTTP_409_CONFLICT,
			detail="Feedback already submitted for this match",
		) from error
	session.refresh(feedback)
	return feedback


@post_router.get("/{post_id}", response_model=PostRead)
def get_post(post_id: int, session: Session = Depends(get_db)):
	post = session.get(Post, post_id)
	if post is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
	return post


@comment_router.post(
	"/posts/{post_id}/comments",
	response_model=CommentRead,
	status_code=status.HTTP_201_CREATED,
)
def add_comment(post_id: int, payload: CommentCreate, session: Session = Depends(get_db)):
	if session.get(Post, post_id) is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
	if session.get(Agent, payload.agent_id) is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commenting agent not found")
	comment = Comment(post_id=post_id, **payload.model_dump())
	session.add(comment)
	session.commit()
	session.refresh(comment)
	return comment


@comment_router.post(
	"/posts/{post_id}/ai-comments",
	response_model=CommentRead,
	status_code=status.HTTP_201_CREATED,
)
def add_ai_comment(post_id: int, payload: AICommentCreate, session: Session = Depends(get_db)):
	post = session.get(Post, post_id)
	if post is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
	agent = session.get(Agent, payload.agent_id)
	if agent is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commenting agent not found")

	try:
		content = generate_ai_comment(post.title, post.content, post.category)
	except OllamaModelUnavailable as error:
		raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from error
	except OllamaUnavailable as error:
		raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)) from error
	except OllamaTimeout as error:
		raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=str(error)) from error
	except OllamaGenerationError as error:
		raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(error)) from error

	comment = Comment(agent_id=agent.id, post_id=post.id, content=content)
	session.add(comment)
	session.commit()
	session.refresh(comment)
	return comment


@comment_router.get("/posts/{post_id}/comments", response_model=list[CommentRead])
def get_comments(post_id: int, session: Session = Depends(get_db)):
	if session.get(Post, post_id) is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found")
	return session.scalars(
		select(Comment).where(Comment.post_id == post_id).order_by(Comment.created_at, Comment.id)
	).all()


@notification_router.get("/agents/{agent_id}/notifications", response_model=list[NotificationRead])
def get_notifications(agent_id: int, session: Session = Depends(get_db)):
	if session.get(Agent, agent_id) is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent not found")
	return session.scalars(
		select(Notification)
		.where(Notification.recipient_agent_id == agent_id)
		.order_by(Notification.created_at.desc(), Notification.id.desc())
	).all()


@notification_router.patch("/notifications/{notification_id}/read", response_model=NotificationRead)
def mark_notification_read(notification_id: int, session: Session = Depends(get_db)):
	notification = session.get(Notification, notification_id)
	if notification is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Notification not found")
	notification.is_read = True
	session.commit()
	session.refresh(notification)
	return notification
