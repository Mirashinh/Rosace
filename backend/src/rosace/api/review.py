"""The optional AI review. Only these routes can lead to a request to OpenAI, and of them only
"sign-in", "models" and "review" do.
"""

from __future__ import annotations

from fastapi import APIRouter, Response

from ..schemas import (
    ChatGPTStatus,
    ReviewModel,
    ReviewRequest,
    ReviewState,
    SignInRequest,
)
from .services import S

router = APIRouter()


@router.get("/chatgpt")
async def chatgpt_status(s: S) -> ChatGPTStatus:
    return await s.chatgpt.status()


@router.post("/chatgpt/sign-in", status_code=202)
async def sign_in(s: S, body: SignInRequest) -> ChatGPTStatus:
    """Opens the browser. The event stream tells how it went."""
    await s.chatgpt.sign_in(body.account)
    return await s.chatgpt.status()


@router.post("/chatgpt/sign-in/cancel")
async def cancel_sign_in(s: S) -> ChatGPTStatus:
    await s.chatgpt.cancel_sign_in()
    return await s.chatgpt.status()


@router.post("/chatgpt/sign-out")
async def sign_out(s: S) -> ChatGPTStatus:
    await s.reviews.cancel()
    await s.chatgpt.sign_out()
    return await s.chatgpt.status()


@router.get("/chatgpt/models")
async def chatgpt_models(s: S) -> list[ReviewModel]:
    return await s.reviewer.models()


@router.get("/songs/{song_id}/review")
def song_review(s: S, song_id: str, steady: bool = True) -> ReviewState | None:
    """How far the review of the current draft is, and what one would send. Sends nothing."""
    return s.reviews.state(song_id, steady)


@router.post("/songs/{song_id}/review", status_code=202)
async def start_review(s: S, song_id: str, body: ReviewRequest) -> ReviewState:
    return await s.reviews.start(song_id, body)


@router.post("/songs/{song_id}/review/cancel", status_code=204)
async def cancel_review(s: S, song_id: str) -> Response:
    await s.reviews.cancel(song_id)
    return Response(status_code=204)
