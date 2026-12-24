"""Admission control for the documented single-worker API deployment."""
import math
import os
import time
from collections import Counter, OrderedDict, deque

import anyio
from starlette.datastructures import Headers
from starlette.responses import JSONResponse

from ..services.auth_service import decode_access_token


UPLOADS = {
    "/audio/transcribe", "/offense/identify-voice",
    "/tutor/irac-coach-file", "/tutor/quiz/grade-file",
}
AI_ROUTES = UPLOADS | {
    "/audio/synthesize", "/offense/identify", "/tutor/explain",
    "/tutor/irac-coach", "/tutor/quiz/generate", "/tutor/quiz/grade",
}


def positive_setting(name, default):
    value = int(os.getenv(name, default))
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value


class MinuteWindows:
    """One event loop owns these buckets. Admission has no intervening await."""

    def __init__(self):
        self.buckets = OrderedDict()

    def admit(self, rules, now):
        cutoff = now - 60
        while self.buckets:
            oldest = next(iter(self.buckets))
            if self.buckets[oldest][-1] > cutoff:
                break
            del self.buckets[oldest]

        wait = 0
        for key, limit in rules:
            events = self.buckets.get(key)
            if events:
                while events and events[0] <= cutoff:
                    events.popleft()
                if len(events) >= limit:
                    wait = max(wait, math.ceil(events[0] + 60 - now))
        if wait:
            return wait
        if len(self.buckets) + sum(k not in self.buckets for k, _ in rules) > 16384:
            return 60
        for key, _ in rules:
            self.buckets.setdefault(key, deque()).append(now)
            self.buckets.move_to_end(key)
        return 0


class RequestLimits:
    def __init__(self, app):
        self.app = app
        self.windows = MinuteWindows()
        self.ip_rpm = positive_setting("API_IP_RPM", 60)
        self.ai_rpm = positive_setting("AI_CLIENT_RPM", 6)
        self.upload_rpm = positive_setting("UPLOAD_CLIENT_RPM", 3)
        self.global_rpm = positive_setting("AI_GLOBAL_RPM", 20)
        self.auth_rpm = positive_setting("AUTH_IP_RPM", 5)
        self.max_ai = positive_setting("AI_MAX_CONCURRENT", 4)
        self.max_uploads = positive_setting("UPLOAD_MAX_CONCURRENT", 2)
        self.max_per_client = positive_setting("AI_CLIENT_MAX_CONCURRENT", 2)
        self.client_slots = Counter()
        self.active_ai = 0
        self.active_uploads = 0

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        root = scope.get("root_path", "").rstrip("/")
        if root and path.startswith(root + "/"):
            path = path[len(root):]
        if scope["type"] != "http" or not path.startswith("/api/v1/"):
            return await self.app(scope, receive, send)

        route = path[len("/api/v1"):].rstrip("/")
        method = scope["method"]
        peer = (scope.get("client") or ("unknown",))[0]
        headers = Headers(scope=scope)

        async def reject(status, detail, retry=0):
            response = JSONResponse({"detail": detail}, status_code=status,
                                    headers={"Retry-After": str(retry)} if retry else {})
            await response(scope, receive, send)

        now = time.monotonic()
        rules = [("api-global", 600), (("ip", peer), self.ip_rpm)]
        if method == "POST" and route in {"/auth/login", "/auth/register", "/auth/reset-password", "/auth/google/start"}:
            rules.extend([(("auth", peer), self.auth_rpm), ("auth-global", 60)])
        wait = self.windows.admit(rules, now)
        if wait:
            return await reject(429, "Too many requests. Please try again later.", wait)

        ai = route in AI_ROUTES and (method == "POST" or (method == "GET" and route == "/audio/synthesize"))
        upload = ai and route in UPLOADS
        if ai:
            clients = [("ip", peer)]
            rules = [("ai-global", self.global_rpm), (("ai-ip", peer), self.ai_rpm)]
            if upload:
                rules.append((("upload-ip", peer), self.upload_rpm))
            if route.startswith("/tutor/"):
                scheme, _, token = headers.get("authorization", "").partition(" ")
                claims = decode_access_token(token) if scheme.lower() == "bearer" and token else None
                subject = (claims or {}).get("sub")
                if not isinstance(subject, str) or not subject.isascii() or not subject.isdecimal():
                    return await reject(401, "Sign in with a valid account to use the tutor.")
                rules.append((("ai-user", subject), self.ai_rpm))
                clients.append(("user", subject))
                if upload:
                    rules.append((("upload-user", subject), self.upload_rpm))
            busy_client = any(self.client_slots[key] >= self.max_per_client for key in clients)
            if busy_client or self.active_ai >= self.max_ai or (upload and self.active_uploads >= self.max_uploads):
                return await reject(429, "All processing slots are busy. Please retry shortly.", 2)
            wait = self.windows.admit(rules, now)
            if wait:
                return await reject(429, "AI request limit reached. Please try again later.", wait)
            self.active_ai += 1
            self.active_uploads += int(upload)
            self.client_slots.update(clients)
        try:
            if method == "POST":
                # Bound actual bytes before FastAPI parses JSON or spools multipart files.
                limit = 26 * 1024 * 1024 if upload else 128 * 1024
                length = headers.get("content-length", "")
                if length and (not length.isascii() or not length.isdecimal() or len(length) > 12):
                    return await reject(400, "Invalid content length.")
                if length and int(length) > limit:
                    return await reject(413, "Request body exceeds the allowed size.")
                body = bytearray()
                with anyio.move_on_after(30) as deadline:
                    while True:
                        message = await receive()
                        if message["type"] == "http.disconnect":
                            return
                        chunk = message.get("body", b"")
                        if len(body) + len(chunk) > limit:
                            return await reject(413, "Request body exceeds the allowed size.")
                        body.extend(chunk)
                        if not message.get("more_body", False):
                            break
                if deadline.cancel_called:
                    return await reject(408, "Request upload timed out.")
                pending = True

                async def replay():
                    nonlocal pending
                    if pending:
                        pending = False
                        return {"type": "http.request", "body": bytes(body), "more_body": False}
                    return await receive()

                await self.app(scope, replay, send)
            else:
                await self.app(scope, receive, send)
        finally:
            if ai:
                self.active_ai -= 1
                self.active_uploads -= int(upload)
                for key in clients:
                    self.client_slots[key] -= 1
                    if not self.client_slots[key]:
                        del self.client_slots[key]
