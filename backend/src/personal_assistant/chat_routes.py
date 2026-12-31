"""Routes for the list of chats, their messages, the models and feedback."""

from typing import Annotated, Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, StringConstraints

from personal_assistant.chats import Chats, ChatSummary, Rating, browser_messages
from personal_assistant.models import AllModels, ModelInfo, ModelsUnavailable
from personal_assistant.replies import Replies

NOT_FOUND = "This chat doesn't exist"


class ChatMessages(BaseModel):
    messages: list[dict[str, Any]]


class ChatChange(BaseModel):
    title: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
        | None
    ) = None
    archived: bool | None = None
    pinned: bool | None = None


class Feedback(BaseModel):
    reply_id: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    rating: Rating


class Suggestions(BaseModel):
    suggestions: list[str]


def chat_routes(chats: Chats, models: AllModels, replies: Replies) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/models")
    async def list_models() -> list[ModelInfo]:  # pyright: ignore[reportUnusedFunction]
        """The default first."""
        try:
            return await models.available()
        except ModelsUnavailable:
            raise HTTPException(503, "Ollama isn't answering") from None

    @router.get("/chats")
    async def list_chats() -> list[ChatSummary]:  # pyright: ignore[reportUnusedFunction]
        listed = await chats.listed()
        for chat in listed:
            chat.model = chat.model and models.renamed(chat.model)
        return listed

    @router.get("/chats/{chat_id}")
    async def read_chat(chat_id: str) -> ChatMessages:  # pyright: ignore[reportUnusedFunction]
        saved = await chats.messages(chat_id)
        if saved is None:
            raise HTTPException(404, NOT_FOUND)
        ratings = chats.ratings(chat_id)
        messages = [
            message.model_dump(mode="json", by_alias=True, exclude_none=True)
            for message in browser_messages(saved)
        ]
        for message in messages:
            if rating := ratings.get(message["id"]):
                message["metadata"]["submittedFeedback"] = {"type": rating}
        return ChatMessages(messages=messages)

    @router.patch("/chats/{chat_id}")
    async def change_chat(  # pyright: ignore[reportUnusedFunction]
        chat_id: str, body: ChatChange
    ) -> ChatSummary:
        kept = body.model_dump(include={"archived", "pinned"}, exclude_none=True)
        changed = await chats.change(chat_id, kept, body.title)
        if changed is None:
            raise HTTPException(404, NOT_FOUND)
        return changed

    @router.delete("/chats/{chat_id}", status_code=204)
    async def delete_chat(chat_id: str) -> None:  # pyright: ignore[reportUnusedFunction]
        # A reply still being written would save the chat again.
        await replies.stop_chat(chat_id)
        if await chats.summary(chat_id) is None:
            raise HTTPException(404, NOT_FOUND)
        await chats.delete(chat_id)

    @router.put("/chats/{chat_id}/feedback", status_code=204)
    async def rate(chat_id: str, body: Feedback) -> None:  # pyright: ignore[reportUnusedFunction]
        saved = await chats.messages(chat_id)
        if not any(message.id == body.reply_id for message in browser_messages(saved or [])):
            raise HTTPException(404, "This reply doesn't exist")
        chats.rate(chat_id, body.reply_id, body.rating)

    @router.post("/chats/{chat_id}/suggestions")
    async def suggestions(chat_id: str) -> Suggestions:  # pyright: ignore[reportUnusedFunction]
        return Suggestions(suggestions=await replies.suggest(chat_id))

    return router
