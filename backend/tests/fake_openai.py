"""A stand-in for OpenAI on this computer, as strict as its documentation.

It checks PKCE, uses every refresh token once, and refuses requests that the real service says it
refuses. ``behave`` changes how it answers. Nothing in the tests ever reaches the internet.
"""

from __future__ import annotations

import base64
import hashlib
import json
import threading
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from guitar_ai.review.chatgpt import SCOPES, Endpoints

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
REJECTED = {
    "background", "conversation", "max_output_tokens", "metadata", "previous_response_id",
    "prompt", "safety_identifier", "temperature", "top_p", "truncation", "user",
}  # fmt: skip


class FakeOpenAI:
    def __init__(self):
        self.requests: list[tuple[str, dict]] = []  # path, and what was sent
        self.behave: dict = {}
        self.answers: list = []  # of the model, in order: text, or a function of the request
        self.codes: dict[str, dict] = {}
        self.access: dict[str, float] = {}  # token -> when it expires
        self.refresh: dict[str, bool] = {}  # token -> still unused
        self.lasts = 3600
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                fake._get(self)

            def do_POST(self):
                fake._post(self)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self._server.server_port}"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    @property
    def endpoints(self) -> Endpoints:
        u = self.url
        return Endpoints(self.issuer, f"{u}/authorize", f"{u}/token", f"{u}/revoke", f"{u}/keys")

    issuer = "https://auth.openai.com"

    def asked(self, path: str) -> list[dict]:
        return [sent for p, sent in self.requests if p == path]

    def browser(self, url: str) -> bool:
        """What the owner does: open the page, allow it, and be sent back to the app."""
        threading.Thread(target=self._visit, args=(url,), daemon=True).start()
        return True

    @staticmethod
    def _visit(url: str) -> None:
        try:
            urllib.request.urlopen(url, timeout=10).read()
        except (urllib.error.HTTPError, OSError):
            pass

    # -- authorisation ---------------------------------------------------------

    def _get(self, http) -> None:
        url = urlsplit(http.path)
        sent = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/keys":
            key = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key()))
            return _reply(http, 200, {"keys": [key | {"kid": "k1", "alg": "RS256", "use": "sig"}]})
        self.requests.append((url.path, sent))
        if url.path == "/models":
            if not self._allowed(http):
                return _reply(http, 401, {"detail": "no"})
            models = [
                {"slug": "gpt-6.2-sol", "display_name": "GPT-6.2 Sol", "visibility": "list"},
                {"slug": "gpt-6.3-astra", "display_name": "GPT-6.3 Astra", "visibility": "list"},
                {"slug": "internal", "display_name": "Internal", "visibility": "hide"},
            ]
            return _reply(http, 200, {"models": models})
        assert url.path == "/authorize"
        if self.behave.get("deny"):
            back = {"error": "access_denied", "state": sent["state"]}
        else:
            first = sent["client_id"] == "dynamic_agent_client"
            issued = f"oaiapp_{uuid.uuid4().hex}" if first else sent["client_id"]
            code = uuid.uuid4().hex
            self.codes[code] = sent | {"client_id": issued}
            back = {"code": code, "state": sent["state"]} | ({"client_id": issued} if first else {})
        back |= self.behave.get("callback", {})
        http.send_response(302)
        http.send_header("Location", f"{sent['redirect_uri']}?{urlencode(back)}")
        http.end_headers()

    def _post(self, http) -> None:
        raw = http.rfile.read(int(http.headers["Content-Length"]))
        path = urlsplit(http.path).path
        if path == "/responses":
            return self._respond(http, json.loads(raw))
        sent = {k: v[0] for k, v in parse_qs(raw.decode()).items()}
        self.requests.append((path, sent))
        if status := self.behave.get(path):
            return _reply(http, status, {"error": "server_error"})
        if path == "/revoke":
            self.refresh.pop(sent["token"], None)
            http.send_response(200)
            http.send_header("Content-Length", "0")
            return http.end_headers()
        assert path == "/token" and sent["resource"] == "https://api.openai.com/v1"
        if sent["grant_type"] == "refresh_token":
            if not self.refresh.get(sent["refresh_token"]):
                return _reply(http, 400, {"error": "invalid_grant"})
            self.refresh[sent["refresh_token"]] = False
            return _reply(http, 200, self._tokens())
        asked = self.codes.pop(sent["code"], None)
        digest = hashlib.sha256(sent["code_verifier"].encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        if (
            not asked
            or asked["code_challenge"] != challenge
            or asked["redirect_uri"] != sent["redirect_uri"]
            or asked["client_id"] != sent["client_id"]
        ):
            return _reply(http, 400, {"error": "invalid_grant"})
        now = int(time.time())
        claims = {
            "iss": self.issuer, "aud": sent["client_id"], "sub": "user-1", "iat": now,
            "exp": now + 3600, "nonce": asked["nonce"], "email": "player@example.com",
        } | self.behave.get("claims", {})  # fmt: skip
        key = self.behave.get("signed_by", KEY)
        id_token = jwt.encode(claims, key, algorithm="RS256", headers={"kid": "k1"})
        _reply(http, 200, self._tokens() | {"id_token": id_token})

    def _tokens(self) -> dict:
        access, refresh = f"access-{uuid.uuid4().hex}", f"refresh-{uuid.uuid4().hex}"
        self.access[access] = time.time() + self.lasts
        self.refresh[refresh] = True
        return {
            "access_token": access,
            "refresh_token": refresh,
            "token_type": "Bearer",
            "expires_in": self.lasts,
            "scope": self.behave.get("scope", SCOPES),
        }

    def _allowed(self, http) -> bool:
        token = http.headers.get("Authorization", "").removeprefix("Bearer ")
        return self.access.get(token, 0) > time.time()

    # -- the model -------------------------------------------------------------

    def _respond(self, http, body: dict) -> None:
        self.requests.append(("/responses", body))
        if not self._allowed(http):
            return _reply(http, 401, {"detail": "The signed identity was not accepted"})
        kinds = {part["type"] for item in body["input"] for part in item["content"]}
        if body["store"] is not False or body["stream"] is not True or REJECTED & set(body):
            return _reply(http, 400, {"error": {"code": "invalid_request"}})
        if not kinds <= {"input_text", "input_image"}:
            code = "subscription_sharing_unsupported_capability"
            return _reply(http, 400, {"error": {"code": code}})
        answer = self.answers.pop(0) if self.answers else '{"changes": []}'
        if callable(answer):
            answer = answer(body)
        if isinstance(answer, tuple):  # a refusal before the stream starts
            return _reply(http, *answer)
        http.send_response(200)
        http.send_header("Content-Type", "text/event-stream")
        http.end_headers()
        events = answer if isinstance(answer, list) else said(answer)
        for event in events:
            if isinstance(event, threading.Event):
                event.wait(20)
                continue
            line = f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"
            try:
                http.wfile.write(line.encode())
                http.wfile.flush()
            except OSError:
                return


def said(text: str) -> list[dict]:
    """The events of a complete answer, in two pieces."""
    half = len(text) // 2
    return [
        {"type": "response.created"},
        {"type": "response.output_text.delta", "delta": text[:half]},
        {"type": "response.output_text.delta", "delta": text[half:]},
        {"type": "response.completed", "response": {"status": "completed"}},
    ]


def _reply(http, status: int, body: dict) -> None:
    data = json.dumps(body).encode()
    http.send_response(status)
    http.send_header("Content-Type", "application/json")
    http.send_header("Content-Length", str(len(data)))
    http.end_headers()
    http.wfile.write(data)
