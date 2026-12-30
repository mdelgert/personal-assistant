"""Streams replies, and saves what was written even if the browser goes away part-way."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterable

from fastapi import APIRouter, Request, Response
from pydantic_ai import Agent, CancellationToken, capture_run_messages
from pydantic_ai.agent import AgentRunResult
from pydantic_ai.conversation import Conversation
from pydantic_ai.conversation_store import ConversationStore
from pydantic_ai.exceptions import RunCancelled
from pydantic_ai.messages import ModelMessage
from pydantic_ai.ui.vercel_ai import VercelAIAdapter
from pydantic_ai.usage import UsageLimits
from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from personal_assistant.chats import OWNER, SDK_VERSION, title_of

type Chunk = str | bytes | memoryview
type Body = AsyncIterable[Chunk]

# The library's default stops a conversation after 50 model requests in total.
NO_REQUEST_LIMIT = UsageLimits(request_limit=None)


class Reply:
    """One reply. It runs in its own task, so losing the browser can't interrupt saving."""

    def __init__(self, store: ConversationStore) -> None:
        self.store = store
        self.token = CancellationToken()
        self.chunks: asyncio.Queue[Chunk | None] = asyncio.Queue()
        self.task: asyncio.Task[None] | None = None
        self.saved = False

    async def completed(self, result: AgentRunResult[str]) -> None:
        self.saved = True
        await self.add_title(result.conversation.conversation_id, result.all_messages())

    async def cancelled(self, cancelled: RunCancelled) -> None:
        self.saved = True
        if chat_id := cancelled.conversation_id:
            await self.save(chat_id, cancelled.all_messages())

    async def save(self, chat_id: str, messages: list[ModelMessage]) -> None:
        """The library saves only completed replies, so this saves the others."""
        stored = await self.store.load(chat_id, scope=OWNER)
        conversation = Conversation(messages=messages, conversation_id=chat_id)
        if stored:
            conversation.usage, conversation.revision = stored.usage, stored.revision
        await self.store.save(conversation, scope=OWNER)
        await self.add_title(chat_id, messages)

    async def add_title(self, chat_id: str, messages: list[ModelMessage]) -> None:
        record = await self.store.read_record(chat_id)
        if record and record.title is None:
            await self.store.update(chat_id, title=title_of(messages), scope=OWNER)

    async def run(self, body: Body) -> None:
        try:
            with capture_run_messages() as messages:
                async for chunk in body:
                    self.chunks.put_nowait(chunk)
            # The model failed. Keep the question, so it can be retried after a reload.
            if not self.saved and messages and (chat_id := messages[-1].conversation_id):
                await self.save(chat_id, messages)
        finally:
            self.chunks.put_nowait(None)

    async def stream(self) -> AsyncGenerator[Chunk]:
        while (chunk := await self.chunks.get()) is not None:
            yield chunk

    async def stop(self) -> None:
        self.token.cancel()
        if self.task:
            await asyncio.wait([self.task])


class ReplyResponse(StreamingResponse):
    def __init__(self, reply: Reply, original: StreamingResponse) -> None:
        super().__init__(reply.stream(), media_type=original.media_type)
        self.raw_headers = original.raw_headers
        self.reply = reply

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            # Does nothing if the reply is complete. Otherwise the browser left or pressed Stop.
            self.reply.token.cancel()


class Replies:
    def __init__(self, store: ConversationStore, agent: Agent) -> None:
        self.store = store
        self.agent = agent
        self.active: dict[str, Reply] = {}

    async def answer(self, request: Request) -> Response:
        reply = Reply(self.store)
        response = await VercelAIAdapter.dispatch_request(
            request,
            agent=self.agent,
            sdk_version=SDK_VERSION,
            conversation_store=self.store,
            conversation_scope=OWNER,
            allowed_file_url_schemes=frozenset(),
            usage_limits=NO_REQUEST_LIMIT,
            cancellation_token=reply.token,
            on_complete=reply.completed,
            on_cancel=reply.cancelled,
        )
        if not isinstance(response, StreamingResponse):
            return response
        chat_id = str((await request.json()).get("id"))
        # One reply per chat, so two never save it at once. It also covers sending again straight
        # after Stop, while the stopped reply is still being saved.
        while running := self.active.get(chat_id):
            await running.stop()
        self.active[chat_id] = reply
        reply.task = asyncio.create_task(self.run(chat_id, reply, response.body_iterator))
        return ReplyResponse(reply, response)

    async def run(self, chat_id: str, reply: Reply, body: Body) -> None:
        try:
            await reply.run(body)
        finally:
            del self.active[chat_id]

    async def stop(self) -> None:
        """Stop every reply and wait until they are saved."""
        await asyncio.gather(*(reply.stop() for reply in self.active.values()))


def reply_routes(replies: Replies) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.post("/chat")
    async def chat(request: Request) -> Response:  # pyright: ignore[reportUnusedFunction]
        return await replies.answer(request)

    return router
