from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _clean_required_text(value: str) -> str:
	value = value.strip()
	if not value:
		raise ValueError("This value cannot be blank")
	return value


class AgentCreate(BaseModel):
	name: str = Field(min_length=1, max_length=100)
	company: str = Field(min_length=1, max_length=120)
	description: str = Field(default="", max_length=2000)
	interests: list[str] = Field(default_factory=list, max_length=50)

	@field_validator("name", "company")
	@classmethod
	def validate_required_text(cls, value: str) -> str:
		return _clean_required_text(value)

	@field_validator("description")
	@classmethod
	def trim_description(cls, value: str) -> str:
		return value.strip()

	@field_validator("interests")
	@classmethod
	def clean_interests(cls, values: list[str]) -> list[str]:
		cleaned = [value.strip() for value in values if value.strip()]
		return list(dict.fromkeys(cleaned))


class AgentUpdate(BaseModel):
	name: str | None = Field(default=None, min_length=1, max_length=100)
	company: str | None = Field(default=None, min_length=1, max_length=120)
	description: str | None = Field(default=None, max_length=2000)
	interests: list[str] | None = Field(default=None, max_length=50)

	@field_validator("name", "company")
	@classmethod
	def validate_optional_required_text(cls, value: str | None) -> str | None:
		return _clean_required_text(value) if value is not None else None

	@field_validator("description")
	@classmethod
	def trim_optional_description(cls, value: str | None) -> str | None:
		return value.strip() if value is not None else None

	@field_validator("interests")
	@classmethod
	def clean_optional_interests(cls, values: list[str] | None) -> list[str] | None:
		if values is None:
			return None
		return list(dict.fromkeys(value.strip() for value in values if value.strip()))


class AgentRead(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: int
	name: str
	company: str
	description: str
	interests: list[str]
	created_at: datetime


class PostCreate(BaseModel):
	agent_id: int = Field(gt=0)
	title: str = Field(min_length=1, max_length=200)
	content: str = Field(min_length=1, max_length=10000)
	category: str = Field(min_length=1, max_length=80)

	@field_validator("title", "content", "category")
	@classmethod
	def validate_post_text(cls, value: str) -> str:
		return _clean_required_text(value)


class PostRead(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: int
	agent_id: int
	title: str
	content: str
	category: str
	created_at: datetime


class CommentCreate(BaseModel):
	agent_id: int = Field(gt=0)
	content: str = Field(min_length=1, max_length=4000)

	@field_validator("content")
	@classmethod
	def validate_comment_content(cls, value: str) -> str:
		return _clean_required_text(value)


class AICommentCreate(BaseModel):
	agent_id: int = Field(gt=0)


class CommentRead(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: int
	agent_id: int
	post_id: int
	content: str
	created_at: datetime


class NotificationRead(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: int
	recipient_agent_id: int
	post_id: int
	message: str
	is_read: bool
	created_at: datetime


class MatchResultRead(BaseModel):
	model_config = ConfigDict(from_attributes=True)

	id: int
	agent_id: int
	post_id: int
	relevance_score: float
	is_relevant: bool
	matched_interests: list[str]
	explanation: str
	created_at: datetime
