"""Saved chats. The server's copy is the only one that counts."""

from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from pydantic_ai.conversation_store import ConversationStore
from pydantic_ai.messages import ModelMessage, ModelRequest, UserPromptPart
from pydantic_ai.ui.vercel_ai import VercelAIAdapter
from pydantic_ai_harness.conversation_store import SqliteConversationStore

OWNER = "owner"
SDK_VERSION = 7
TITLE_LENGTH = 60


class ChatSummary(BaseModel):
    id: str
    title: str
    updated_at: datetime


class ChatMessages(BaseModel):
    messages: list[dict[str, Any]]


def open_store(data_dir: Path) -> ConversationStore:
    return SqliteConversationStore(database=data_dir / "conversations.db")


def title_of(messages: list[ModelMessage]) -> str:
    """The start of the owner's first message."""
    for message in messages:
        for part in message.parts if isinstance(message, ModelRequest) else ():
            if isinstance(part, UserPromptPart):
                items = [part.content] if isinstance(part.content, str) else part.content
                text = " ".join(" ".join(i for i in items if isinstance(i, str)).split())
                if text:
                    return text if len(text) <= TITLE_LENGTH else f"{text[:TITLE_LENGTH]}…"
    return "New chat"


def chat_routes(store: ConversationStore) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/chats")
    async def list_chats() -> list[ChatSummary]:  # pyright: ignore[reportUnusedFunction]
        """Most recent first."""
        return [
            ChatSummary(
                id=record.conversation_id,
                title=record.title or "New chat",
                updated_at=record.updated_at,
            )
            for record in await store.list_conversations(scope=OWNER, limit=200)
        ]

    @router.get("/chats/{chat_id}")
    async def read_chat(chat_id: str) -> ChatMessages:  # pyright: ignore[reportUnusedFunction]
        conversation = await store.load(chat_id, scope=OWNER)
        if conversation is None:
            raise HTTPException(404, "This chat doesn't exist")
        messages = VercelAIAdapter.dump_messages(conversation.messages, sdk_version=SDK_VERSION)
        return ChatMessages(
            messages=[
                message.model_dump(mode="json", by_alias=True, exclude_none=True)
                for message in messages
            ]
        )

    return router
