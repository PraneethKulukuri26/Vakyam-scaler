"""Inbound HTTP ASGI middlewares: request ID correlation, body limits, security headers."""

import asyncio
import json
import re
import time
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from voice_engine.core.logging import request_id_ctx

REQUEST_ID_HEADER = "X-Request-ID"
_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def resolve_request_id(raw_header: str | None) -> str:
    """Validate and bound client-supplied request IDs or generate a new one."""
    if raw_header:
        cleaned = raw_header.strip()
        if _SAFE_REQUEST_ID_RE.match(cleaned):
            return cleaned
    return f"req_{uuid4().hex[:16]}"


class RequestIDMiddleware:
    """Pure ASGI middleware attaching bounded correlation IDs to state, logs, and headers."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        request_id = resolve_request_id(headers.get(REQUEST_ID_HEADER))
        state = scope.setdefault("state", {})
        if isinstance(state, dict):
            state["request_id"] = request_id

        token = request_id_ctx.set(request_id)

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                response_headers = MutableHeaders(scope=message)
                response_headers[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            request_id_ctx.reset(token)


class SecurityHeadersMiddleware:
    """Pure ASGI middleware adding defensive HTTP security headers."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.setdefault("X-Content-Type-Options", "nosniff")
                headers.setdefault("X-Frame-Options", "DENY")
                headers.setdefault("Referrer-Policy", "no-referrer")
                headers.setdefault("Permissions-Policy", "microphone=(), camera=()")
                if not str(scope.get("path", "")).startswith(("/docs", "/redoc")):
                    headers.setdefault("Cache-Control", "no-store")
            await send(message)

        await self.app(scope, receive, send_with_security_headers)


class _BodyLimitExceededError(Exception):
    """Internal sentinel raised while streaming an oversized request body."""


class _UploadTimeoutError(Exception):
    """Internal sentinel raised when client upload body reception stalls or expires."""


class RequestSizeLimitMiddleware:
    """ASGI middleware enforcing upload body byte and reception-timeout bounds."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_body_bytes: int,
        upload_timeout_seconds: float | None = None,
    ) -> None:
        self.app = app
        self._max_body_bytes = max_body_bytes
        self._upload_timeout_seconds = upload_timeout_seconds

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        raw_content_length = headers.get("content-length")
        if raw_content_length is not None:
            try:
                content_length = int(raw_content_length)
            except ValueError:
                await self._send_error(
                    scope,
                    send,
                    status_code=400,
                    code="INVALID_CONTENT_LENGTH",
                    message="Invalid Content-Length header.",
                )
                return

            if content_length > self._max_body_bytes:
                await self._send_error(
                    scope,
                    send,
                    status_code=413,
                    code="PAYLOAD_TOO_LARGE",
                    message=(
                        f"Request body exceeds maximum allowed size of "
                        f"{self._max_body_bytes} bytes."
                    ),
                )
                return

        received_bytes = 0
        body_complete = False
        limit_exceeded = False
        upload_timed_out = False
        response_started = False
        upload_deadline = (
            time.monotonic() + self._upload_timeout_seconds
            if self._upload_timeout_seconds is not None
            else None
        )

        async def limited_receive() -> Message:
            nonlocal received_bytes, body_complete, limit_exceeded, upload_timed_out
            if not body_complete and upload_deadline is not None:
                remaining = upload_deadline - time.monotonic()
                if remaining <= 0:
                    upload_timed_out = True
                    raise _UploadTimeoutError()
                try:
                    message = await asyncio.wait_for(receive(), timeout=remaining)
                except TimeoutError as exc:
                    upload_timed_out = True
                    raise _UploadTimeoutError() from exc
            else:
                message = await receive()

            if message["type"] == "http.request":
                body = message.get("body", b"")
                received_bytes += len(body)
                if received_bytes > self._max_body_bytes:
                    limit_exceeded = True
                    raise _BodyLimitExceededError()
                if not message.get("more_body", False):
                    body_complete = True
            return message

        async def tracked_send(message: Message) -> None:
            nonlocal response_started
            if limit_exceeded or upload_timed_out:
                return
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except (_BodyLimitExceededError, _UploadTimeoutError):
            pass

        if upload_timed_out and not response_started:
            await self._send_error(
                scope,
                send,
                status_code=408,
                code="UPLOAD_TIMEOUT",
                message="Client audio upload timed out before completion.",
            )
        elif limit_exceeded and not response_started:
            await self._send_error(
                scope,
                send,
                status_code=413,
                code="PAYLOAD_TOO_LARGE",
                message=(
                    f"Request body exceeds maximum allowed size of "
                    f"{self._max_body_bytes} bytes."
                ),
            )

    @staticmethod
    async def _send_error(
        scope: Scope,
        send: Send,
        *,
        status_code: int,
        code: str,
        message: str,
    ) -> None:
        state = scope.get("state")
        request_id = state.get("request_id") if isinstance(state, dict) else None
        error_obj: dict[str, object] = {"code": code, "message": message}
        extra_headers: dict[str, str] = {}
        if isinstance(request_id, str):
            error_obj["request_id"] = request_id
            extra_headers[REQUEST_ID_HEADER] = request_id

        response = JSONResponse(
            status_code=status_code,
            content=json.loads(json.dumps({"success": False, "error": error_obj})),
            headers=extra_headers,
        )
        await response(scope, _empty_receive, send)


async def _empty_receive() -> Message:
    return {"type": "http.disconnect"}
