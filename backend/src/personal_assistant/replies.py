"""Streams replies, and saves what was written even if the browser goes away part-way."""

import asyncio
import json
from collections.abc import AsyncGenerator, AsyncIterable
from typing import Any, Protocol
from uuid import uuid4

from anyio.to_thread import run_sync
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic_ai import Agent, CancellationToken, capture_run_messages
from pydantic_ai.agent import AgentRunResult
from pydantic_ai.exceptions import RunCancelled, UsageLimitExceeded
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.ui.vercel_ai import VercelAIAdapter, VercelAIEventStream
from pydantic_ai.ui.vercel_ai.response_types import BaseChunk, MessageMetadataChunk
from pydantic_ai.usage import UsageLimits
from starlette.responses import StreamingResponse
from starlette.types import Message, Receive, Scope, Send

from personal_assistant.agent import Output
from personal_assistant.chats import OWNER, SDK_VERSION, Chats, about, has_images
from personal_assistant.clock import Clock
from personal_assistant.connectors import Connectors
from personal_assistant.images import LARGEST_BODY, BadImage, clean_message
from personal_assistant.instruction_routes import instructions
from personal_assistant.models import AllModels, ModelInfo, ModelsUnavailable, fallback
from personal_assistant.preferences import Preferences
from personal_assistant.questions import Question
from personal_assistant.suggestions import suggest
from personal_assistant.texts import BadText

type Chunk = str | bytes | memoryview
type Body = AsyncIterable[Chunk]

# A reply that uses tools asks the model again after each one. These stop it going round forever.
REQUESTS_PER_REPLY = 20
REQUESTS_PER_CHAT = 1000


VOICE_INSTRUCTIONS = (
    "The owner is talking with you. Your reply is read aloud and shown on a screen. Keep the "
    "spoken part to one to three short, conversational sentences, without emoji. Code and tables "
    "are shown but not read aloud. So when the owner asks for code, a table or a list, always "
    "write it out in full in Markdown: code in a fenced code block, a table with | signs, a list "
    "with - signs."
)


class Listener(Protocol):
    """Reads replies aloud."""

    async def begin(self, chat_id: str, reply: Reply) -> None: ...
    async def written(self, reply: Reply, chunk: dict[str, Any]) -> None: ...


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

    def __init__(self, chats: Chats, model: str, listener: Listener | None = None) -> None:
        self.chats = chats
        self.model = model
        self.id = str(uuid4())
        self.token = CancellationToken()
        self.chunks: asyncio.Queue[Chunk | None] = asyncio.Queue()
        self.task: asyncio.Task[None] | None = None
        self.saved = False
        self.finished = False
        self.listener = listener

    async def completed(self, result: AgentRunResult[Output]) -> AsyncGenerator[BaseChunk]:
        self.saved = True
        yield MessageMetadataChunk(message_metadata=about(result.response))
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
                    if self.listener:
                        await self.read_aloud(self.listener, chunk)
            # The model failed. Keep the question, so it can be retried after a reload.
            if not self.saved and messages and (chat_id := messages[-1].conversation_id):
                await self.save(chat_id, messages)
        finally:
            self.finished = True
            self.chunks.put_nowait(None)

    async def read_aloud(self, listener: Listener, chunk: Chunk) -> None:
        data = chunk.removeprefix("data: ") if isinstance(chunk, str) else ""
        if data.startswith("{"):
            await listener.written(self, json.loads(data))

    def progress(self, call_id: str, done: float, total: float | None, message: str | None) -> None:
        """Goes straight to the page, between the other pieces of the reply. It isn't saved."""
        data = {"call": call_id, "done": done, "total": total, "message": message}
        chunk = {"type": "data-progress", "data": data, "transient": True}
        self.chunks.put_nowait(f"data: {json.dumps(chunk)}\n\n")

    async def question(self, question: Question) -> None:
        """Sent like progress. Closing the page stops the reply, and with it the question."""
        chunk = {"type": "data-question", "data": question.model_dump(), "transient": True}
        self.chunks.put_nowait(f"data: {json.dumps(chunk)}\n\n")
        if self.listener and question.open:
            await self.listener.written(self, chunk)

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


async def read_body(request: Request) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > LARGEST_BODY:
            raise HTTPException(413, "This message is too large")
    return bytes(body)


def request_with(request: Request, body: dict[str, Any]) -> Request:
    """The same request with another body."""

    async def receive() -> Message:
        return {"type": "http.request", "body": json.dumps(body).encode(), "more_body": False}

    return Request(request.scope, receive)


class Replies:
    def __init__(
        self,
        chats: Chats,
        agent: Agent[None, Output],
        models: AllModels,
        connectors: Connectors,
        preferences: Preferences,
        clock: Clock,
    ) -> None:
        self.chats = chats
        self.agent = agent
        self.models = models
        self.connectors = connectors
        self.preferences = preferences
        self.clock = clock
        self.voices: dict[str, Listener] = {}
        self.active: dict[str, Reply] = {}
        self.suggesting: set[asyncio.Task[list[str]]] = set()

    async def model_for(self, chat_id: str, asked: object) -> ModelInfo:
        """The model the owner picked, else the one this chat used last, else the default."""
        chat = await self.chats.summary(chat_id)
        wanted = asked or (chat and chat.model)
        wanted = wanted and self.models.renamed(str(wanted))
        models = await self.models.available()
        found = next((model for model in models if model.name == wanted), None)
        if asked and not found:
            raise HTTPException(422, "This model isn't available")
        # A chat can remember a model that was removed since.
        found = found or fallback(models, new_chat=not wanted)
        if not found:
            raise HTTPException(422, "No model is chosen. Pick one, or add a service in Settings")
        return found

    async def answer(self, request: Request) -> Response:
        try:
            body = json.loads(await read_body(request))
            chat_id, asked = str(body["id"]), body.get("model")
            listener = self.voices.get(str(body.get("voice")))
            sent = [message for message in body["messages"] if message["role"] == "user"]
            images = sum([await run_sync(clean_message, message) for message in sent])
        except (BadImage, BadText) as problem:
            raise HTTPException(422, str(problem)) from None
        except ValueError, KeyError, TypeError, AttributeError:
            raise HTTPException(422, "Not a chat request") from None
        self.clock.set_zone(body.get("zone"))
        try:
            model = await self.model_for(chat_id, asked)
        except ModelsUnavailable:
            raise HTTPException(503, "Ollama isn't answering") from None
        if not model.images and (images or has_images(await self.chats.messages(chat_id) or [])):
            raise HTTPException(422, f"{model.name} can't see images. Choose another model")
        length = sum(len(part.get("text", "")) for each in sent for part in each["parts"])
        # A token is about four letters. Ollama would cut off the start without a word.
        if model.context and length > 4 * model.context:
            raise HTTPException(422, f"This is too long for {model.name}")
        used = await self.chats.requests(chat_id)
        if used >= REQUESTS_PER_CHAT:
            raise HTTPException(409, "This chat is too long. Start a new one")
        reply = Reply(self.chats, model.name, listener)
        response = await ReplyAdapter.dispatch_request(
            request_with(request, body),
            agent=self.agent,
            model=self.models.open(model.name),
            toolsets=self.connectors.toolsets(
                sees_images=model.images, show=reply.progress, show_question=reply.question
            ),
            # The voice rules come last, because what it says must stay fit to be read aloud.
            instructions=[
                instructions(self.preferences),
                *([VOICE_INSTRUCTIONS] if listener else []),
            ],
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
        if listener:
            await listener.begin(chat_id, reply)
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
            info = await self.model_for(chat_id, None)
            # Suggestions aren't worth paying for.
            name = await self.models.free() if info.cloud else info.name
        except ModelsUnavailable, HTTPException:
            return []
        if not name:
            return []
        model = self.models.open(name)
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

    async def cut(self, chat_id: str, reply: Reply, heard: int) -> None:
        """Stop a spoken reply, and save only the first `heard` letters of it."""
        await reply.stop()
        await self.chats.shorten(chat_id, reply.id, heard)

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
