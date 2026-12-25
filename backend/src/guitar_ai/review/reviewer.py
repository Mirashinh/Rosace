"""Who reads a passage. One small interface, and today one answer to it.

``ChatGPTReviewer`` calls OpenAI's Responses API with the owner's ChatGPT plan:
https://developers.openai.com/siwc/token-sharing-open-source/models-and-inference
That route takes text and pictures, but **no audio**: the model sees the recording, it does not
hear it. A provider that accepts audio could be added here as a second class.
"""

from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import AsyncIterator, Callable
from contextlib import suppress
from dataclasses import dataclass
from typing import Protocol

import httpx

from ..schemas import ReviewModel
from .chatgpt import ChatGPT, _error_code, _json, new_client
from .errors import USAGE_PAGE, ReviewError

API = "https://api.openai.com/v1"
LONGEST_ANSWER = 200_000  # characters; a real one has a few thousand
LONGEST_WAIT = 900.0  # seconds for one answer
PAUSES = (3, 10, 30)  # seconds before trying again when OpenAI is busy


@dataclass(frozen=True)
class Picture:
    caption: str
    media_type: str
    data: bytes


@dataclass(frozen=True)
class Question:
    """Everything that is sent about a passage. If it is not in here, it stays on this Mac."""

    instructions: str
    facts: dict  # the draft, as JSON
    pictures: list[Picture]
    schema_name: str
    schema: dict  # the only shape of answer that is accepted


class Reviewer(Protocol):
    async def models(self) -> list[ReviewModel]: ...

    async def ask(self, model: str, question: Question) -> str:
        """The answer as text. Still untrusted: whoever asked must check it."""
        ...


class ChatGPTReviewer:
    def __init__(self, account: ChatGPT, api: str = API, wait: Callable = asyncio.sleep):
        self._account, self._api, self._wait = account, api, wait

    async def models(self) -> list[ReviewModel]:
        async with new_client() as client:
            reply = await self._send(client, "GET", "/models")
            async with _closing(reply):
                await reply.aread()
        listed = _json(reply).get("models")
        return [
            ReviewModel(id=m["slug"], name=str(m.get("display_name") or m["slug"])[:80])
            for m in (listed if isinstance(listed, list) else [])
            if isinstance(m, dict)
            and m.get("visibility") == "list"
            and isinstance(m.get("slug"), str)
        ]

    async def ask(self, model: str, question: Question) -> str:
        content: list[dict] = [{"type": "input_text", "text": json.dumps(question.facts)}]
        for picture in question.pictures:
            data = base64.b64encode(picture.data).decode()
            content += [
                {"type": "input_text", "text": picture.caption},
                {"type": "input_image", "image_url": f"data:{picture.media_type};base64,{data}"},
            ]
        body = {
            "model": model,
            "instructions": question.instructions,
            "input": [{"role": "user", "content": content}],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": question.schema_name,
                    "schema": question.schema,
                    "strict": True,
                }
            },
            "store": False,
            "stream": True,
        }
        try:
            async with asyncio.timeout(LONGEST_WAIT), new_client() as client:
                reply = await self._send(client, "POST", "/responses", body)
                async with _closing(reply):
                    return await _read_answer(reply)
        except TimeoutError:
            raise ReviewError("The answer took too long.", "skip") from None
        except httpx.HTTPError:
            # "from None": the original error carries the request, with the token in it.
            raise ReviewError("The connection to OpenAI broke off. Go on later.") from None

    async def _send(
        self, client: httpx.AsyncClient, method: str, path: str, body: dict | None = None
    ) -> httpx.Response:
        """An open answer with status 200. Waits and tries again only where that can help."""
        renewed, pauses = False, list(PAUSES)
        token = await self._account.access_token()
        while True:
            request = client.build_request(
                method, self._api + path, json=body, headers={"Authorization": f"Bearer {token}"}
            )
            try:
                reply = await client.send(request, stream=True)
            except httpx.HTTPError:
                raise ReviewError("OpenAI could not be reached. Check the connection.") from None
            if reply.status_code == 200:
                return reply
            async with _closing(reply):
                with suppress(httpx.HTTPError):
                    await reply.aread()
            code = _error_code(_json(reply)) if reply.is_stream_consumed else None
            if reply.status_code == 401 and not renewed:
                renewed = True
                token = await self._account.access_token(rejected=token)
                continue
            if reply.status_code >= 500 and pauses:
                await self._wait(pauses.pop(0))
                continue
            raise _explain(reply.status_code, code)


class _closing:
    def __init__(self, reply: httpx.Response):
        self._reply = reply

    async def __aenter__(self):
        return self._reply

    async def __aexit__(self, *_):
        await self._reply.aclose()


def _explain(status: int | None, code: object) -> ReviewError:
    """Our own words for a refusal. OpenAI's text is not repeated: it could contain anything."""
    if code == "subscription_sharing_usage_limit_exceeded" or status == 429:
        return ReviewError(
            "You reached a usage limit of your ChatGPT plan, or the one you set for GuitarAI."
            f" See {USAGE_PAGE}. What is finished is kept, and you can go on later."
        )
    if code == "subscription_sharing_user_not_eligible":
        return ReviewError("ChatGPT does not allow this for your account or workspace.")
    if code == "subscription_sharing_unsupported_capability" or status in (400, 404, 413, 422):
        return ReviewError(
            "OpenAI did not accept the request. Try another model: this one may not read pictures."
        )
    if status == 401:
        return ReviewError("OpenAI did not accept your sign-in. Continue with ChatGPT.", "sign in")
    if status == 403:
        return ReviewError("OpenAI does not allow this for your account, plan or country.")
    if status is None or status >= 500:
        return ReviewError("OpenAI is not available right now. What is finished is kept.")
    return ReviewError(f"OpenAI answered with an unexpected status ({status}).")


async def _events(reply: httpx.Response) -> AsyncIterator[dict]:
    """The events of a stream. Lines that are no event are skipped."""
    size = 0
    async for line in reply.aiter_lines():
        size += len(line)
        if size > 20 * LONGEST_ANSWER:
            raise ReviewError("The answer was far too long, so it was refused.", "skip")
        if line.startswith("data:"):
            with suppress(ValueError):
                event = json.loads(line[5:])
                if isinstance(event, dict):
                    yield event


async def _read_answer(reply: httpx.Response) -> str:
    """Only an answer that OpenAI says is complete counts."""
    text = ""
    async for event in _events(reply):
        kind = event.get("type")
        if kind == "response.output_text.delta":
            text += str(event.get("delta", ""))
            if len(text) > LONGEST_ANSWER:
                raise ReviewError("The answer was far too long, so it was refused.", "skip")
        elif kind in ("response.refusal.delta", "response.refusal.done"):
            raise ReviewError("The model declined to review this passage.", "skip")
        elif kind == "response.completed":
            return text
        elif kind == "response.incomplete":
            raise ReviewError("The model stopped before it was done.", "skip")
        elif kind in ("response.failed", "error"):
            details = event.get("response")
            code = _error_code(details if isinstance(details, dict) else event)
            raise _explain(None, code or event.get("code"))
    raise ReviewError("The answer broke off. Go on to try this passage again.")
