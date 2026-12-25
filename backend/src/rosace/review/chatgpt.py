"""Sign in with ChatGPT, so that a review can use the owner's own plan.

The documented flow for open-source and locally hosted apps, and nothing else:
https://developers.openai.com/siwc/token-sharing-open-source/sign-in

* The system browser opens OpenAI's page. This app never sees a password.
* OpenAI answers on a port of this computer that is only open during a sign-in.
* Tokens live in the macOS Keychain. They are never logged, never part of an error message and
  never sent to the interface.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
import uuid
import webbrowser
from collections.abc import Callable
from contextlib import suppress
from dataclasses import asdict, dataclass, field
from typing import Protocol
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import jwt

from ..schemas import ChatGPTAccount, ChatGPTStatus
from .errors import OFFLINE, SIGN_IN_AGAIN, ReviewError

log = logging.getLogger("rosace.review")

APP_NAME = "Rosace"
FIRST_TIME = "dynamic_agent_client"  # stands for "register me"; never saved as our own ID
USE_PLAN = "chatgpt.tokens.use.direct"
SCOPES = f"openid profile email offline_access resource.invoke {USE_PLAN}"
CALLBACK = "/auth/callback"
PATIENCE = 600.0  # seconds to finish signing in
EARLY = 120.0  # refresh this long before a token expires
# These say that the refresh token itself is worthless. Anything else may be temporary.
SESSION_OVER = {
    "invalid_grant",
    "invalid_refresh_token",
    "token_expired",
    "refresh_token_expired",
    "refresh_token_invalidated",
    "refresh_token_reused",
}


@dataclass(frozen=True)
class Endpoints:
    """OpenAI's official addresses. Only tests use others, and no setting can change them."""

    issuer: str = "https://auth.openai.com"
    authorize: str = "https://auth.openai.com/api/accounts/authorize"
    token: str = "https://auth.openai.com/api/accounts/oauth/token"
    revoke: str = "https://auth.openai.com/api/accounts/oauth/revoke"
    keys: str = "https://auth.openai.com/.well-known/jwks.json"
    resource: str = "https://api.openai.com/v1"


class Vault(Protocol):
    """Where the secrets are kept."""

    def load(self) -> str | None: ...
    def save(self, text: str) -> None: ...


class Keychain:
    """The macOS Keychain, by name: keyring could otherwise pick a plain file."""

    SERVICE, ITEM = "Rosace", "ChatGPT sign-in"
    EARLIER = "GuitarAI"  # the app's first name; a sign-in from then still counts

    def load(self) -> str | None:
        return self._ask(
            lambda chain: (
                chain.get_password(self.SERVICE, self.ITEM)
                or chain.get_password(self.EARLIER, self.ITEM)
            )
        )

    def save(self, text: str) -> None:
        self._ask(lambda chain: chain.set_password(self.SERVICE, self.ITEM, text))

    def _ask(self, question: Callable):
        from keyring.backends.macOS import Keyring
        from keyring.errors import KeyringError

        try:
            return question(Keyring())
        except KeyringError:
            message = "macOS did not give access to the Keychain. Allow it and try again."
            raise ReviewError(message) from None


@dataclass
class Tokens:
    access: str = field(repr=False)
    refresh: str | None = field(repr=False)
    expires_at: float
    refresh_from: float  # OpenAI refuses to renew a token earlier than this


@dataclass
class Account:
    """One registration: this app, for one person in one workspace."""

    client_id: str
    subject: str
    email: str | None
    scopes: list[str]
    tokens: Tokens | None  # None after signing out


@dataclass
class _State:
    host: str  # names this installation to OpenAI; no secret, and says nothing about its owner
    accounts: list[Account] = field(default_factory=list)
    active: str | None = None  # client_id

    @classmethod
    def read(cls, text: str | None) -> _State:
        if not text:
            return cls(host=f"urn:uuid:{uuid.uuid4()}")
        data = json.loads(text)
        accounts = [
            Account(**{**a, "tokens": Tokens(**a["tokens"]) if a["tokens"] else None})
            for a in data["accounts"]
        ]
        return cls(data["host"], accounts, data["active"])

    def find(self, client_id: str | None) -> Account | None:
        return next((a for a in self.accounts if a.client_id == client_id), None)


@dataclass
class _Attempt:
    """The secrets of one sign-in. They are forgotten when it ends."""

    known: Account | None  # signing in again
    state: str = field(default_factory=lambda: secrets.token_urlsafe(32), repr=False)
    nonce: str = field(default_factory=lambda: secrets.token_urlsafe(32), repr=False)
    verifier: str = field(default_factory=lambda: secrets.token_urlsafe(64), repr=False)
    redirect_uri: str = ""

    @property
    def challenge(self) -> str:
        digest = hashlib.sha256(self.verifier.encode()).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def new_client() -> httpx.AsyncClient:
    """Redirects stay off and the environment is ignored: a token goes where we say, or nowhere."""
    return httpx.AsyncClient(
        follow_redirects=False, trust_env=False, timeout=httpx.Timeout(30, read=180)
    )


class ChatGPT:
    def __init__(
        self,
        offline: bool,
        vault: Vault | None = None,
        endpoints: Endpoints = Endpoints(),
        open_browser: Callable[[str], bool] = webbrowser.open,
        wait: Callable = asyncio.sleep,
    ):
        self.offline = offline
        self.endpoints = endpoints
        self.on_change: Callable[[ChatGPTStatus], None] = lambda _: None
        self._vault = vault or Keychain()
        self._open_browser = open_browser
        self._wait = wait
        self._cached: _State | None = None
        self._lock = asyncio.Lock()  # a refresh token works once, so only one may use it
        self._signing_in: asyncio.Task | None = None
        self._message: str | None = None

    # -- for the interface ---------------------------------------------------

    async def status(self) -> ChatGPTStatus:
        if self.offline:
            return ChatGPTStatus(available=False, message=OFFLINE)
        state = await self._load()
        active = state.find(state.active)
        return ChatGPTStatus(
            available=True,
            signed_in=bool(active and active.tokens),
            plan_allowed=bool(active and active.tokens and USE_PLAN in active.scopes),
            email=active.email if active and active.tokens else None,
            accounts=[ChatGPTAccount(id=a.client_id, email=a.email) for a in state.accounts],
            signing_in=self._signing_in is not None,
            message=self._message,
        )

    async def sign_in(self, account_id: str | None = None) -> None:
        """Open the browser. The rest happens in the background, when OpenAI answers."""
        if self.offline:
            raise ReviewError(OFFLINE)
        await self.cancel_sign_in()
        state = await self._load()
        known = state.find(account_id)
        if account_id and not known:
            raise LookupError("This account is not known here")
        active = state.find(state.active)
        if active and active.tokens and active is not known:
            raise ReviewError("Sign out first, then continue with another account.")
        await self._save(state)  # the name of this installation must exist before the first time
        attempt = _Attempt(known)
        answer: asyncio.Future[dict[str, str]] = asyncio.get_running_loop().create_future()
        server = await asyncio.start_server(
            lambda r, w: self._answer_callback(r, w, attempt, answer), "127.0.0.1", 0, limit=16384
        )
        port = server.sockets[0].getsockname()[1]
        attempt.redirect_uri = f"http://127.0.0.1:{port}{CALLBACK}"
        self._message = None
        self._signing_in = asyncio.create_task(self._finish_sign_in(server, attempt, answer))
        await self._announce()
        url = f"{self.endpoints.authorize}?{urlencode(self._request(state, attempt))}"
        if not await asyncio.to_thread(self._open_browser, url):
            await self.cancel_sign_in()
            raise ReviewError("The browser could not be opened.")

    async def cancel_sign_in(self) -> None:
        if task := self._signing_in:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    async def sign_out(self) -> None:
        """End the session at OpenAI, then forget the tokens here. Always forgets them."""
        await self.cancel_sign_in()
        async with self._lock:
            state = await self._load()
            account = state.find(state.active)
            if not account or not account.tokens:
                return
            ended = not self.offline and await self._revoke(account)
            account.tokens = None
            state.active = None
            await self._save(state)
        self._message = (
            None
            if ended
            else "Signed out on this Mac. OpenAI did not confirm it, so also disconnect Rosace in"
            " your ChatGPT settings."
        )
        await self._announce()

    async def access_token(self, rejected: str | None = None) -> str:
        """A token that works now. ``rejected`` is one that OpenAI just refused."""
        if self.offline:
            raise ReviewError(OFFLINE)
        async with self._lock:
            state = await self._load()
            account = state.find(state.active)
            if not account or not (tokens := account.tokens):
                raise ReviewError("Continue with ChatGPT first.", "sign in")
            if USE_PLAN not in account.scopes:
                raise ReviewError(
                    "You are signed in, but Rosace may not use your ChatGPT plan. Continue with"
                    " ChatGPT again and allow it.",
                    "sign in",
                )
            now = time.time()
            due = now >= max(tokens.expires_at - EARLY, tokens.refresh_from)
            if due or now >= tokens.expires_at or rejected == tokens.access:
                await self._refresh(state, account)
            return account.tokens.access

    async def _announce(self) -> None:
        self.on_change(await self.status())

    # -- signing in ----------------------------------------------------------

    def _request(self, state: _State, attempt: _Attempt) -> dict[str, str]:
        known = attempt.known
        parameters = {
            "client_id": known.client_id if known else FIRST_TIME,
            "ext_agent_host_id": state.host,
            "response_type": "code",
            "redirect_uri": attempt.redirect_uri,
            "scope": SCOPES,
            "resource": self.endpoints.resource,
            "state": attempt.state,
            "nonce": attempt.nonce,
            "code_challenge_method": "S256",
            "code_challenge": attempt.challenge,
        }
        if not known:
            parameters["agent_name_hint"] = APP_NAME
        elif known.email:
            # The optional id_token_hint would skip one click, but put a token in an address.
            parameters["login_hint"] = known.email
        if known and USE_PLAN not in known.scopes:
            parameters["prompt"] = "consent"  # it was refused before, and is asked for again
        return parameters

    async def _answer_callback(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        attempt: _Attempt,
        answer: asyncio.Future[dict[str, str]],
    ) -> None:
        """A web server with one page. Anything that is not OpenAI's answer changes nothing."""
        status, text = "400 Bad Request", "This is not the answer Rosace is waiting for."
        try:
            request = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 10)
            first, *headers = request.decode("latin-1").split("\r\n")
            method, target, _ = first.split(" ")
            hosts = [h[5:].strip() for h in headers if h.lower().startswith("host:")]
            url = urlsplit(target)
            values = parse_qs(url.query)
            single = {name: v[0] for name, v in values.items() if len(v) == 1}
            if (
                method == "GET"
                and url.path == CALLBACK
                and hosts == [urlsplit(attempt.redirect_uri).netloc]
                and len(single) == len(values)
                and hmac.compare_digest(single.get("state", "").encode(), attempt.state.encode())
                and single.get("iss", self.endpoints.issuer) == self.endpoints.issuer
                and not answer.done()
            ):
                answer.set_result(single)
                status, text = "200 OK", "You can close this page and go back to Rosace."
        except (ValueError, TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            pass
        page = f"<!doctype html><meta charset=utf-8><title>Rosace</title><p>{text}".encode()
        head = (
            f"HTTP/1.1 {status}\r\nContent-Type: text/html; charset=utf-8\r\n"
            f"Content-Length: {len(page)}\r\nConnection: close\r\nCache-Control: no-store\r\n"
            "Referrer-Policy: no-referrer\r\nContent-Security-Policy: default-src 'none'\r\n\r\n"
        )
        with suppress(ConnectionError):
            writer.write(head.encode() + page)
            await writer.drain()
        writer.close()

    async def _finish_sign_in(
        self, server: asyncio.Server, attempt: _Attempt, answer: asyncio.Future[dict[str, str]]
    ) -> None:
        try:
            try:
                values = await asyncio.wait_for(answer, PATIENCE)
            finally:
                server.close()
            account = await self._exchange(attempt, values)
            async with self._lock:
                state = await self._load()
                state.accounts = [a for a in state.accounts if a.client_id != account.client_id]
                state.accounts.insert(0, account)
                state.active = account.client_id
                await self._save(state)
        except TimeoutError:
            self._message = "Signing in took too long. Try again."
        except ReviewError as error:
            self._message = str(error)
        except Exception as error:  # the type only: details could contain an answer from OpenAI
            log.error("Signing in failed: %s", type(error).__name__)
            self._message = "Signing in did not work. Try again."
        finally:
            self._signing_in = None
            await self._announce()

    async def _exchange(self, attempt: _Attempt, values: dict[str, str]) -> Account:
        if "error" in values:
            if values["error"] == "access_denied":
                raise ReviewError("You did not allow it, so nothing has changed.")
            raise ReviewError("OpenAI refused the sign-in. Try again.")
        known = attempt.known
        client_id = values.get("client_id", known.client_id if known else "")
        if known and client_id != known.client_id:
            raise ReviewError("OpenAI answered for another account. Try again.")
        if not client_id or client_id == FIRST_TIME or "code" not in values:
            raise ReviewError("OpenAI did not finish the registration. Try again.")

        reply = await self._post(
            self.endpoints.token,
            {
                "grant_type": "authorization_code",
                "client_id": client_id,
                "code": values["code"],
                "code_verifier": attempt.verifier,
                "redirect_uri": attempt.redirect_uri,
                "resource": self.endpoints.resource,
            },
        )
        body = _json(reply)
        if reply.status_code != 200 or not isinstance(body.get("id_token"), str):
            raise ReviewError("OpenAI did not accept the sign-in. Try again.")
        claims = await self._check_identity(body["id_token"], client_id, attempt.nonce)
        if known and claims["sub"] != known.subject:
            raise ReviewError("That was a different account. Choose “Another account” for it.")
        email = claims.get("email")
        return Account(
            client_id=client_id,
            subject=claims["sub"],
            email=email if isinstance(email, str) else None,
            scopes=str(body.get("scope", "")).split(),
            tokens=_tokens(body),
        )

    async def _check_identity(self, id_token: str, client_id: str, nonce: str) -> dict:
        try:
            async with new_client() as client:
                keys = jwt.PyJWKSet.from_dict(_json(await client.get(self.endpoints.keys)))
            key = keys[jwt.get_unverified_header(id_token)["kid"]]
            claims = jwt.decode(
                id_token,
                key,
                algorithms=["RS256"],
                audience=client_id,
                issuer=self.endpoints.issuer,
                leeway=60,
                options={"require": ["iss", "aud", "exp", "iat", "sub", "nonce"]},
            )
        except (jwt.PyJWTError, KeyError, httpx.HTTPError):
            raise ReviewError("OpenAI's answer could not be verified, so it was refused.") from None
        if not hmac.compare_digest(str(claims["nonce"]).encode(), nonce.encode()):
            raise ReviewError("OpenAI's answer belongs to another sign-in, so it was refused.")
        return claims

    # -- keeping the session -------------------------------------------------

    async def _refresh(self, state: _State, account: Account) -> None:
        if not account.tokens.refresh:
            await self._session_over(state, account)
        reply = await self._post(
            self.endpoints.token,
            {
                "grant_type": "refresh_token",
                "client_id": account.client_id,
                "refresh_token": account.tokens.refresh,
                "resource": self.endpoints.resource,
            },
        )
        body = _json(reply)
        if reply.status_code != 200:
            if _error_code(body) in SESSION_OVER:
                await self._session_over(state, account)
            raise ReviewError("OpenAI could not renew the session. Try again in a moment.")
        account.tokens = _tokens(body, account.tokens.refresh)
        if "scope" in body:
            account.scopes = str(body["scope"]).split()
        await self._save(state)

    async def _session_over(self, state: _State, account: Account) -> None:
        account.tokens = None
        await self._save(state)
        self._message = SIGN_IN_AGAIN
        await self._announce()
        raise ReviewError(SIGN_IN_AGAIN, "sign in")

    async def _revoke(self, account: Account) -> bool:
        form = {
            "token": account.tokens.refresh or account.tokens.access,
            "token_type_hint": "refresh_token" if account.tokens.refresh else "access_token",
            "client_id": account.client_id,
        }
        for pause in (0, 1, 3):
            await self._wait(pause)
            with suppress(ReviewError):
                reply = await self._post(self.endpoints.revoke, form)
                if reply.status_code < 500:
                    return reply.status_code == 200
        return False

    async def _post(self, url: str, form: dict[str, str]) -> httpx.Response:
        try:
            async with new_client() as client:
                return await client.post(url, data=form)
        except httpx.HTTPError:
            # "from None": the original error carries the request, with the secrets in it.
            raise ReviewError("OpenAI could not be reached. Check the connection.") from None

    async def _load(self) -> _State:
        if self._cached is None:
            self._cached = _State.read(await asyncio.to_thread(self._vault.load))
        return self._cached

    async def _save(self, state: _State) -> None:
        self._cached = state
        await asyncio.to_thread(self._vault.save, json.dumps(asdict(state)))


def _json(reply: httpx.Response) -> dict:
    try:
        body = reply.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _error_code(body: dict) -> str | None:
    """OAuth puts the code in "error"; OpenAI's API puts it inside an object with that name."""
    error = body.get("error")
    code = error.get("code") if isinstance(error, dict) else error
    return code if isinstance(code, str) else None


def _tokens(body: dict, previous_refresh: str | None = None) -> Tokens:
    now = time.time()
    access, refresh = body.get("access_token"), body.get("refresh_token", previous_refresh)
    if not isinstance(access, str) or not access:
        raise ReviewError("OpenAI did not send what Rosace needs. Try again.")
    lasts = _number(body.get("expires_in"), 3600)
    refresh_from = _number(body.get("earliest_refresh_at"), 0)
    return Tokens(access, refresh if isinstance(refresh, str) else None, now + lasts, refresh_from)


def _number(value: object, otherwise: float) -> float:
    return float(value) if isinstance(value, (int, float)) else otherwise
