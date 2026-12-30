"""Streams replies, and saves what was written even if the browser goes away part-way."""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterable
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic_ai import Agent, CancellationToken, capture_run_messages
from pydantic_ai.agent import AgentRunResult
from pydantic_ai.exceptions import RunCancelled, UsageLimitExceeded
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.ui.vercel_ai import VercelAIAdapter, VercelAIEventStream
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk, MessageMetadataChunk
from pydantic_ai.usage import UsageLimits
from starlette.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from personal_assistant.agent import Output
from personal_assistant.chats import OWNER, SDK_VERSION, Chats, usage_of
from personal_assistant.connectors import Connectors
from personal_assistant.models import Models, ModelsUnavailable
from personal_assistant.suggestions import suggest

type Chunk = str | bytes | memoryview
type Body = AsyncIterable[Chunk]

# A reply that uses tools asks the model again after each one. These stop it going round forever.
REQUESTS_PER_REPLY = 20
REQUESTS_PER_CHAT = 1000


class ReplyEvents(VercelAIEventStream[None, Output]):
    async def on_error(self, error: Exception) -> AsyncGenerator[BaseChunk]:
        if isinstance(error, UsageLimitExceeded):
            error = RuntimeError(f"it stopped after {REQUESTS_PER_REPLY} steps without finishing")
        async for chunk in super().on_error(error):
            yield chunk


class ReplyAdapter(VercelAIAdapter[None, Output]):
    def build_event_stream(self) -> ReplyEvents:
        return ReplyEvents(
            self.run_input,
            accept=self.accept,
            sdk_version=self.sdk_version,
            server_message_id=self.server_message_id,
            manage_system_prompt=self.manage_system_prompt,
        )


class Reply:
    """One reply. It runs in its own task, so losing the browser can't interrupt saving."""

    def __init__(self, chats: Chats, model: str) -> None:
        self.chats = chats
        self.model = model
        self.id = str(uuid4())
        self.token = CancellationToken()
        self.chunks: asyncio.Queue[Chunk | None] = asyncio.Queue()
        self.task: asyncio.Task[None] | None = None
        self.saved = False

    async def completed(self, result: AgentRunResult[Output]) -> AsyncGenerator[BaseChunk]:
        self.saved = True
        yield MessageMetadataChunk(message_metadata={"usage": usage_of(result.response)})
        await self.chats.after_reply(
            result.conversation.conversation_id, result.all_messages(), self.model
        )

    async def cancelled(self, cancelled: RunCancelled) -> None:
        self.saved = True
        if chat_id := cancelled.conversation_id:
            await self.save(chat_id, cancelled.all_messages())

    async def save(self, chat_id: str, messages: list[ModelMessage]) -> None:
        await self.chats.save_unfinished(chat_id, messages, self.id)
        await self.chats.after_reply(chat_id, messages, self.model)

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
    def __init__(
        self, chats: Chats, agent: Agent[None, Output], models: Models, connectors: Connectors
    ) -> None:
        self.chats = chats
        self.agent = agent
        self.models = models
        self.connectors = connectors
        self.active: dict[str, Reply] = {}
        self.suggesting: set[asyncio.Task[list[str]]] = set()

    async def model_for(self, chat_id: str, asked: object) -> str:
        """The model the owner picked, else the one this chat used last, else the default."""
        chat = await self.chats.summary(chat_id)
        wanted = asked or (chat and chat.model) or self.models.default
        available = {model.name for model in await self.models.available()}
        if asked and asked not in available:
            raise HTTPException(422, "This model isn't available")
        # A chat can remember a model that was removed since.
        return str(wanted) if wanted in available else self.models.default

    async def answer(self, request: Request) -> Response:
        try:
            body = await request.json()
            chat_id, asked = str(body["id"]), body.get("model")
        except ValueError, KeyError, TypeError, AttributeError:
            raise HTTPException(422, "Not a chat request") from None
        try:
            model = await self.model_for(chat_id, asked)
        except ModelsUnavailable:
            raise HTTPException(503, "Ollama isn't answering") from None
        used = await self.chats.requests(chat_id)
        if used >= REQUESTS_PER_CHAT:
            raise HTTPException(409, "This chat is too long. Start a new one")
        reply = Reply(self.chats, model)
        response = await ReplyAdapter.dispatch_request(
            request,
            agent=self.agent,
            model=self.models.open(model),
            toolsets=self.connectors.toolsets(),
            sdk_version=SDK_VERSION,
            # The browser and the saved chat know the reply by the same name.
            run_id=reply.id,
            server_message_id=reply.id,
            conversation_store=self.chats.store,
            conversation_scope=OWNER,
            allowed_file_url_schemes=frozenset(),
            # The library counts from the start of the chat.
            usage_limits=UsageLimits(request_limit=used + REQUESTS_PER_REPLY),
            cancellation_token=reply.token,
            on_complete=reply.completed,
            on_cancel=reply.cancelled,
        )
        if not isinstance(response, StreamingResponse):
            return response
        # The model answers one request at a time, and a reply matters more than suggestions.
        for task in self.suggesting:
            task.cancel()
        # One reply per chat, so two never save it at once. It also covers sending again straight
        # after Stop, while the stopped reply is still being saved.
        await self.stop_chat(chat_id)
        self.active[chat_id] = reply
        reply.task = asyncio.create_task(self.run(chat_id, reply, response.body_iterator))
        return ReplyResponse(reply, response)

    async def suggest(self, chat_id: str) -> list[str]:
        """What the owner might send next, or nothing."""
        messages = await self.chats.messages(chat_id)
        if not messages or chat_id in self.active:
            return []
        if isinstance(messages[-1], ModelResponse) and messages[-1].tool_calls:
            # It waits for the owner to allow a tool call.
            return []
        try:
            model = self.models.open(await self.model_for(chat_id, None))
        except ModelsUnavailable:
            return []
        task = asyncio.create_task(suggest(model, messages))
        self.suggesting.add(task)
        try:
            await asyncio.wait([task])
            return [] if task.cancelled() else task.result()
        finally:
            task.cancel()
            self.suggesting.discard(task)

    async def run(self, chat_id: str, reply: Reply, body: Body) -> None:
        try:
            await reply.run(body)
        finally:
            del self.active[chat_id]

    async def stop_chat(self, chat_id: str) -> None:
        while running := self.active.get(chat_id):
            await running.stop()

    async def stop(self) -> None:
        """Stop every reply and wait until they are saved."""
        await asyncio.gather(*(reply.stop() for reply in self.active.values()))


def reply_routes(replies: Replies) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.post("/chat")
    async def chat(request: Request) -> Response:  # pyright: ignore[reportUnusedFunction]
        return await replies.answer(request)

    return router
