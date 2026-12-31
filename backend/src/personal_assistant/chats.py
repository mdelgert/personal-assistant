"""Saved chats. The server's copy is the only one that counts."""

import asyncio
import sys
import time
from dataclasses import replace
from datetime import datetime
from typing import Any, Literal, cast

from pydantic import BaseModel
from pydantic_ai.conversation import Conversation
from pydantic_ai.conversation_store import ConversationRecord, ConversationStore
from pydantic_ai.messages import (
    BinaryContent,
    ModelMessage,
    ModelRequest,
    ModelResponse,
    ModelResponsePart,
    TextPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.ui.vercel_ai import VercelAIAdapter
from pydantic_ai.ui.vercel_ai.request_types import (
    FileUIPart,
    StepStartUIPart,
    TextUIPart,
    UIMessage,
    UIMessagePart,
)
from pydantic_ai_harness.conversation_store import (
    PostgresConversationStore,
    SqliteConversationStore,
)
from sqlalchemy import delete, select

from personal_assistant.approvals import Approvals
from personal_assistant.database import Database, database_for, put
from personal_assistant.postgres import ChatConnection, ChatConnections
from personal_assistant.settings import Settings
from personal_assistant.tables import feedback
from personal_assistant.texts import as_file

OWNER = "owner"
SDK_VERSION = 7
TITLE_LENGTH = 60
MOST_LISTED = 1000

type Rating = Literal["positive", "negative"]


class ChatSummary(BaseModel):
    id: str
    title: str
    updated_at: datetime
    archived: bool = False
    pinned: bool = False
    model: str | None = None


def open_store(database: Database, inside: ChatConnection | None = None) -> ConversationStore:
    """The chats, beside the app's own tables. With `inside`, in a PostgreSQL transaction."""
    # The library can keep large pictures apart, but then they stay when their chat is deleted.
    together = sys.maxsize
    if database.path:
        return SqliteConversationStore(
            database=database.path.with_name("conversations.db"), media_threshold_bytes=together
        )
    return PostgresConversationStore(
        None if inside else ChatConnections(database.engine),
        connection=inside,
        table="chats",
        media_threshold_bytes=together,
    )


def has_images(messages: list[ModelMessage]) -> bool:
    """Pictures the owner attached, or a tool returned."""
    parts = [part for m in messages if isinstance(m, ModelRequest) for part in m.parts]
    return any(
        isinstance(item, BinaryContent)
        for part in parts
        if isinstance(part, UserPromptPart) and not isinstance(part.content, str)
        for item in part.content
    ) or any(isinstance(part, ToolReturnPart) and part.files for part in parts)


def text_of(prompt: UserPromptPart) -> str:
    """What the owner wrote. If that is nothing, the names of the text files that came with it."""
    items = [prompt.content] if isinstance(prompt.content, str) else prompt.content
    texts = [item for item in items if isinstance(item, str)]
    files = [file[0] for item in texts if (file := as_file(item))]
    return " ".join(item for item in texts if not as_file(item)).strip() or " ".join(files)


def title_of(messages: list[ModelMessage]) -> str:
    """The start of the owner's first message."""
    for message in messages:
        for part in message.parts if isinstance(message, ModelRequest) else ():
            if isinstance(part, UserPromptPart):
                text = " ".join(text_of(part).split())
                if text:
                    return text if len(text) <= TITLE_LENGTH else f"{text[:TITLE_LENGTH]}…"
    return "New chat"


def summary_of(record: ConversationRecord) -> ChatSummary:
    kept = record.metadata or {}
    return ChatSummary(
        id=record.conversation_id,
        title=record.title or "New chat",
        updated_at=record.updated_at,
        archived=kept.get("archived", False),
        pinned=kept.get("pinned", False),
        model=kept.get("model"),
    )


def keep_heard(messages: list[ModelMessage], reply_id: str, heard: int) -> list[ModelMessage]:
    """Shorten a spoken reply to its first `heard` letters. Each piece of text counts one more,
    for the pause after it. What its tools did stays."""
    kept: list[ModelMessage] = []
    for message in messages:
        if isinstance(message, ModelResponse) and message.run_id == reply_id:
            parts: list[ModelResponsePart] = []
            for part in message.parts:
                if isinstance(part, TextPart):
                    content = part.content
                    if heard < len(content):
                        content = content[: max(heard, 0)].rstrip()
                    heard -= len(part.content) + 1
                    if not content:
                        continue
                    part = replace(part, content=content)
                parts.append(part)
            if not parts:
                continue
            message = replace(message, parts=parts)
        kept.append(message)
    return kept


def about(message: ModelMessage) -> dict[str, Any]:
    """In the browser library's names. The input is the whole chat so far."""
    if isinstance(message, ModelRequest):
        return {"custom": {"at": message.timestamp.isoformat()}} if message.timestamp else {}
    usage = message.usage
    return {
        "usage": {
            "inputTokens": usage.input_tokens,
            "outputTokens": usage.output_tokens,
            "totalTokens": usage.input_tokens + usage.output_tokens,
        },
        "custom": {"at": message.timestamp.isoformat(), "model": message.model_name},
    }


def with_file(part: UIMessagePart) -> UIMessagePart:
    if isinstance(part, TextUIPart) and (file := as_file(part.text)):
        return FileUIPart(filename=file[0], url=file[1], media_type="text/plain")
    return part


def browser_messages(messages: list[ModelMessage]) -> list[UIMessage]:
    """The messages as the browser saw them live: one per reply, named after its run."""
    marked = [
        replace(m, metadata={**(m.metadata or {}), "reply": m.run_id, **about(m)})
        if isinstance(m, ModelResponse)
        else replace(m, metadata={**(m.metadata or {}), **about(m)})
        for m in messages
    ]
    shown: list[UIMessage] = []
    for message in VercelAIAdapter.dump_messages(marked, sdk_version=SDK_VERSION):
        if message.role == "user":
            message.parts = [with_file(part) for part in message.parts]
        if message.role == "assistant":
            metadata = cast(dict[str, Any], message.metadata)
            message.id = metadata.pop("reply") or message.id
            if shown and shown[-1].role == "assistant":
                # A reply with tool calls is several responses from the model. If it waited for
                # the owner it is also several runs, and goes by the name of the last one.
                message.parts = [*shown.pop().parts, StepStartUIPart(), *message.parts]
        shown.append(message)
    return shown


class Chats:
    def __init__(self, store: ConversationStore, database: Database, approvals: Approvals) -> None:
        self.store = store
        self.database = database
        self.approvals = approvals
        self.changing = asyncio.Lock()

    async def listed(self) -> list[ChatSummary]:
        """Most recent first."""
        records = await self.store.list_conversations(scope=OWNER, limit=MOST_LISTED)
        return [summary_of(record) for record in records]

    async def summary(self, chat_id: str) -> ChatSummary | None:
        record = await self.store.read_record(chat_id)
        return summary_of(record) if record and record.scope == OWNER else None

    async def messages(self, chat_id: str) -> list[ModelMessage] | None:
        conversation = await self.store.load(chat_id, scope=OWNER)
        return conversation.messages if conversation else None

    async def requests(self, chat_id: str) -> int:
        """How often this chat has asked a model, including replies that were replaced."""
        conversation = await self.store.load(chat_id, scope=OWNER)
        return conversation.usage.requests if conversation else 0

    async def save_unfinished(
        self, chat_id: str, messages: list[ModelMessage], reply_id: str
    ) -> None:
        """The library saves only completed replies, so this saves the others."""
        stored = await self.store.load(chat_id, scope=OWNER)
        conversation = Conversation(messages=messages, conversation_id=chat_id)
        if stored:
            conversation.usage, conversation.revision = stored.usage, stored.revision
        for message in messages:
            if isinstance(message, ModelResponse) and message.run_id == reply_id:
                conversation.usage.requests += 1
                conversation.usage.incr(message.usage)
        await self.store.save(conversation, scope=OWNER)

    async def shorten(self, chat_id: str, reply_id: str, heard: int) -> None:
        stored = await self.store.load(chat_id, scope=OWNER)
        if stored:
            stored.messages = keep_heard(stored.messages, reply_id, heard)
            await self.store.save(stored, scope=OWNER)

    async def after_reply(self, chat_id: str, messages: list[ModelMessage], model: str) -> None:
        """Name a new chat, and remember which model it uses."""
        summary = await self.summary(chat_id)
        record = await self.store.read_record(chat_id)
        if summary and record and record.title is None:
            await self.store.update(chat_id, title=title_of(messages), scope=OWNER)
        if summary and summary.model != model:
            await self.change(chat_id, {"model": model})

    async def change(
        self, chat_id: str, kept: dict[str, Any], title: str | None = None
    ) -> ChatSummary | None:
        # The store replaces all of these details at once, so two changes must not overlap.
        async with self.changing:
            record = await self.store.read_record(chat_id)
            if record is None or record.scope != OWNER:
                return None
            if kept:
                details = {**(record.metadata or {}), **kept}
                record = await self.store.update(chat_id, metadata=details, scope=OWNER)
            if title:
                record = await self.store.update(chat_id, title=title, scope=OWNER)
            return summary_of(record)

    async def delete(self, chat_id: str) -> None:
        await self.store.delete(chat_id, scope=OWNER)
        with self.database.connect() as connection:
            connection.execute(delete(feedback).where(feedback.c.chat_id == chat_id))
        self.approvals.forget(chat_id)

    def rate(self, chat_id: str, reply_id: str, rating: Rating) -> None:
        with self.database.connect() as connection:
            put(
                connection,
                feedback,
                chat_id=chat_id,
                reply_id=reply_id,
                rating=rating,
                created_at=time.time(),
            )

    def ratings(self, chat_id: str) -> dict[str, Rating]:
        with self.database.connect() as connection:
            query = select(feedback.c.reply_id, feedback.c.rating).where(
                feedback.c.chat_id == chat_id
            )
            return {reply_id: rating for reply_id, rating in connection.execute(query)}


async def check_chats(store: ConversationStore) -> int:
    """Opens every chat, as a deploy does with a copy of the data."""
    records = await store.list_conversations(scope=OWNER)
    for record in records:
        conversation = await store.load(record.conversation_id, scope=OWNER)
        assert conversation  # noqa: S101
        browser_messages(conversation.messages)
    return len(records)


if __name__ == "__main__":
    print(f"{asyncio.run(check_chats(open_store(database_for(Settings.from_env()))))} chats open")
