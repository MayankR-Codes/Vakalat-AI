import asyncio
import unittest

import httpx
from starlette.requests import Request
from starlette.responses import Response

from backend.app.api.request_limits import MinuteWindows, RequestLimits
from backend.app.services.auth_service import create_access_token


async def echo(scope, receive, send):
    body = await Request(scope, receive).body()
    await Response(body)(scope, receive, send)


def client(app, ip):
    transport = httpx.ASGITransport(app=app, client=(ip, 1000))
    return httpx.AsyncClient(transport=transport, base_url="http://test")


class RequestLimitTests(unittest.IsolatedAsyncioTestCase):
    def test_window_expires(self):
        windows = MinuteWindows()
        self.assertEqual([windows.admit([("key", 1)], t) for t in [0, 1, 60]], [0, 59, 0])

    async def test_tutor_shares_account_budget_across_ips(self):
        guard = RequestLimits(echo)
        guard.ai_rpm = 2
        headers = {"Authorization": "Bearer " + create_access_token("1")}
        async with client(guard, "a") as a, client(guard, "b") as b:
            for c in [a, b]:
                response = await c.post("/api/v1/tutor/explain", headers=headers)
                self.assertEqual(response.status_code, 200)
            response = await a.post("/api/v1/tutor/quiz/generate", headers=headers)
            self.assertEqual(response.status_code, 429)
            self.assertGreater(int(response.headers["retry-after"]), 0)

    async def test_upload_and_global_budgets(self):
        guard = RequestLimits(echo)
        guard.upload_rpm = 1
        guard.global_rpm = 2
        async with client(guard, "a") as a, client(guard, "b") as b:
            self.assertEqual((await a.post("/api/v1/audio/transcribe")).status_code, 200)
            self.assertEqual((await a.post("/api/v1/offense/identify-voice")).status_code, 429)
            self.assertEqual((await b.post("/api/v1/offense/identify")).status_code, 200)
            self.assertEqual((await b.get("/api/v1/audio/synthesize")).status_code, 429)

    async def test_chunked_limit(self):
        async def chunks():
            yield bytes(128 * 1024)
            yield b"x"

        async with client(RequestLimits(echo), "a") as c:
            response = await c.post("/api/v1/auth/login", content=chunks())
            self.assertEqual(response.status_code, 413)

    async def test_concurrency_and_slot_release(self):
        entered, release = asyncio.Event(), asyncio.Event()

        async def hold(scope, receive, send):
            entered.set()
            await release.wait()
            await echo(scope, receive, send)

        guard = RequestLimits(hold)
        guard.max_ai = 1
        async with client(guard, "a") as a, client(guard, "b") as b:
            first = asyncio.create_task(a.post("/api/v1/audio/transcribe"))
            await entered.wait()
            try:
                self.assertEqual((await b.post("/api/v1/offense/identify")).status_code, 429)
            finally:
                release.set()
                await first
            self.assertEqual((await b.post("/api/v1/offense/identify")).status_code, 200)
            self.assertEqual(guard.active_uploads, 0)
