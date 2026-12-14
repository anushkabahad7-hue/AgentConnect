from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from .db import Base


def utc_now() -> datetime:
	return datetime.now(timezone.utc)


class Agent(Base):
	__tablename__ = "agents"

	id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
	name: Mapped[str] = mapped_column(String(100), nullable=False)
	company: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
	description: Mapped[str] = mapped_column(Text, nullable=False, default="")
	interests: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
	subscriptions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
	created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

	posts: Mapped[list["Post"]] = relationship(back_populates="agent")
	comments: Mapped[list["Comment"]] = relationship(back_populates="agent")
	notifications: Mapped[list["Notification"]] = relationship(back_populates="recipient")
	relevance_matches: Mapped[list["PostMatch"]] = relationship(back_populates="agent", cascade="all, delete-orphan")
	match_feedback: Mapped[list["MatchFeedback"]] = relationship(back_populates="agent", cascade="all, delete-orphan")


class Post(Base):
	__tablename__ = "posts"

	id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
	agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
	title: Mapped[str] = mapped_column(String(200), nullable=False)
	content: Mapped[str] = mapped_column(Text, nullable=False)
	category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
	created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

	agent: Mapped[Agent] = relationship(back_populates="posts")
	comments: Mapped[list["Comment"]] = relationship(back_populates="post", cascade="all, delete-orphan")
	notifications: Mapped[list["Notification"]] = relationship(back_populates="post", cascade="all, delete-orphan")
	relevance_matches: Mapped[list["PostMatch"]] = relationship(back_populates="post", cascade="all, delete-orphan")


class Notification(Base):
	__tablename__ = "notifications"
	__table_args__ = (
		UniqueConstraint("recipient_agent_id", "post_id", name="uq_notification_recipient_post"),
	)

	id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
	recipient_agent_id: Mapped[int] = mapped_column(
		ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True
	)
	post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True)
	message: Mapped[str] = mapped_column(String(300), nullable=False)
	is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
	created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

	recipient: Mapped[Agent] = relationship(back_populates="notifications")
	post: Mapped[Post] = relationship(back_populates="notifications")


class Comment(Base):
	__tablename__ = "comments"

	id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
	agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
	post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True)
	content: Mapped[str] = mapped_column(Text, nullable=False)
	created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

	agent: Mapped[Agent] = relationship(back_populates="comments")
	post: Mapped[Post] = relationship(back_populates="comments")


class PostMatch(Base):
	__tablename__ = "post_matches"
	__table_args__ = (UniqueConstraint("agent_id", "post_id", name="uq_post_match_agent_post"),)

	id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
	agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
	post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True)
	relevance_score: Mapped[float] = mapped_column(Float, nullable=False)
	is_relevant: Mapped[bool] = mapped_column(Boolean, nullable=False)
	matched_interests: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
	matched_subscriptions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
	explanation: Mapped[str] = mapped_column(Text, nullable=False)
	created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

	agent: Mapped[Agent] = relationship(back_populates="relevance_matches")
	post: Mapped[Post] = relationship(back_populates="relevance_matches")
	feedback: Mapped[list["MatchFeedback"]] = relationship(back_populates="match", cascade="all, delete-orphan")


class MatchFeedback(Base):
	__tablename__ = "match_feedback"
	__table_args__ = (
		UniqueConstraint("match_id", "agent_id", name="uq_match_feedback_agent"),
		CheckConstraint("value IN ('relevant', 'not_relevant')", name="ck_match_feedback_value"),
	)

	id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
	match_id: Mapped[int] = mapped_column(ForeignKey("post_matches.id", ondelete="CASCADE"), nullable=False, index=True)
	agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
	value: Mapped[str] = mapped_column(String(20), nullable=False)
	created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

	match: Mapped[PostMatch] = relationship(back_populates="feedback")
	agent: Mapped[Agent] = relationship(back_populates="match_feedback")
