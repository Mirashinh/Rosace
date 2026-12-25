"""What can go wrong in a review, in words for people. Never put a token or an answer in one."""

from __future__ import annotations

from typing import Literal

USAGE_PAGE = "https://chatgpt.com/settings/usage"


class ReviewError(Exception):
    """``then`` says what follows: ask to sign in, stop the review, or skip this passage."""

    def __init__(self, message: str, then: Literal["sign in", "stop", "skip"] = "stop"):
        super().__init__(message)
        self.then = then


OFFLINE = "The AI review is off, because GuitarAI was started offline (GUITAR_AI_OFFLINE=1)."
SIGN_IN_AGAIN = "ChatGPT ended this session. Continue with ChatGPT again to go on."
