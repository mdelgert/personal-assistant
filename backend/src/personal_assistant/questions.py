"""Questions that an MCP server asks the owner while one of its tools runs.

This is apart from approvals: a question can only come from a call that was already allowed, and
its answer goes to the server and nowhere else. An open question isn't saved, because it ends with
the reply it belongs to.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from jsonschema import ValidationError as BadAnswer
from jsonschema.validators import validator_for
from mcp.types import ElicitRequestFormParams, ElicitRequestParams, ElicitResult
from pydantic import AnyHttpUrl, BaseModel, TypeAdapter
from referencing import Registry

# Less than the 5 minutes after which the library gives up on a silent server.
ANSWER_SECONDS = 4 * 60
QUESTIONS_PER_CALL = 10

type Action = Literal["accept", "decline", "cancel"]


class Question(BaseModel):
    id: str
    call: str
    """The tool call it came from."""
    server: str
    message: str
    form: dict[str, Any] | None = None
    """The JSON schema of the answer."""
    link: str | None = None
    """An address to open instead of a form."""
    open: bool = True


class Answer(BaseModel):
    action: Action
    content: dict[str, Any] | None = None


type ShowQuestion = Callable[[Question], Awaitable[None]]
"""Given a question when it opens, and once more when it has closed."""


async def show_no_question(question: Question) -> None:
    pass


def question_from(server: str, call_id: str, asked: ElicitRequestParams) -> Question:
    question = Question(id=str(uuid4()), call=call_id, server=server, message=asked.message)
    if isinstance(asked, ElicitRequestFormParams):
        question.form = asked.requested_schema
    else:
        # Refuses anything but a web address. Special letters that look like others become plain.
        question.link = str(TypeAdapter(AnyHttpUrl).validate_python(asked.url))
    return question


class Questions:
    def __init__(self) -> None:
        self.waiting: dict[str, tuple[Question, asyncio.Future[Answer]]] = {}

    async def ask(self, question: Question, show: ShowQuestion) -> ElicitResult:
        """Wait for the owner. No answer in time counts as Cancel."""
        answer = asyncio.get_running_loop().create_future()
        self.waiting[question.id] = question, answer
        await show(question)
        try:
            async with asyncio.timeout(ANSWER_SECONDS):
                given = await answer
        except TimeoutError:
            given = Answer(action="cancel")
        finally:
            del self.waiting[question.id]
        await show(question.model_copy(update={"open": False}))
        return ElicitResult(action=given.action, content=given.content)

    def answer(self, question_id: str, answer: Answer) -> None:
        if question_id not in self.waiting:
            raise HTTPException(409, "This question has closed")
        question, waiting = self.waiting[question_id]
        if answer.action != "accept" or question.form is None:
            answer = Answer(action=answer.action)
        else:
            answer.content = answer.content or {}
            try:
                check = validator_for(question.form)
                # The empty registry stops a form from loading anything from elsewhere.
                check(question.form, registry=Registry()).validate(answer.content)  # pyright: ignore[reportUnknownMemberType]
            except BadAnswer as problem:
                where = "".join(f"{step}: " for step in problem.absolute_path)
                raise HTTPException(422, f"{where}{problem.message}") from None
        if not waiting.done():
            waiting.set_result(answer)


def question_routes(questions: Questions) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/questions")
    def waiting() -> list[Question]:  # pyright: ignore[reportUnusedFunction]
        return [question for question, _ in questions.waiting.values()]

    @router.post("/questions/{question_id}", status_code=204)
    async def answer(question_id: str, answer: Answer) -> None:  # pyright: ignore[reportUnusedFunction]
        questions.answer(question_id, answer)

    return router
