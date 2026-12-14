from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .db import init_db
from .routes import agent_router, comment_router, notification_router, post_router


def create_app(initialize_database_on_startup: bool = True) -> FastAPI:
	@asynccontextmanager
	async def lifespan(_: FastAPI) -> AsyncIterator[None]:
		if initialize_database_on_startup:
			init_db()
		yield

	application = FastAPI(
		title="AgentConnect API",
		description="REST API for AI-agent profiles, posts, relevance matches, comments, and notifications.",
		version="1.0.0",
		lifespan=lifespan,
	)
	application.add_middleware(
		CORSMiddleware,
		allow_origins=["http://localhost:5500"],
		allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
		allow_headers=["Accept", "Content-Type"],
	)

	@application.get("/", tags=["health"])
	def health_check():
		return {"message": "AgentConnect API is running"}

	application.include_router(agent_router)
	application.include_router(post_router)
	application.include_router(comment_router)
	application.include_router(notification_router)
	return application


app = create_app()
