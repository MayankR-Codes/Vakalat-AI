import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, patch

from google.api_core.exceptions import BadRequest, ServiceUnavailable
from langchain_core.runnables import RunnableLambda

from backend.app.services.answer_cache import AnswerCache
from backend.app.services.gemini import Gemini


class AnswerDeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_repeat_calls_share_work_and_cache_is_account_scoped(self):
        cache = AnswerCache(ttl=900)
        generate = AsyncMock(side_effect=["first", "other account", "guest", "expired"])
        key = ("tutor", 1, "Explain BNS Section 304", "en", False)
        with patch("backend.app.services.answer_cache.monotonic", return_value=10):
            results = await asyncio.gather(cache.resolve(key, generate), cache.resolve(key, generate))
            self.assertCountEqual(results, [("first", "MISS"), ("first", "HIT")])
            self.assertEqual(await cache.resolve(("tutor", 2, *key[2:]), generate), ("other account", "MISS"))
            self.assertEqual(await cache.resolve(None, generate), ("guest", "BYPASS"))
        with patch("backend.app.services.answer_cache.monotonic", return_value=911):
            self.assertEqual(await cache.resolve(key, generate), ("expired", "MISS"))
        self.assertEqual(generate.await_count, 4)

    async def test_failed_generation_is_not_cached(self):
        cache = AnswerCache(ttl=900)
        generate = AsyncMock(side_effect=[RuntimeError(), "recovered"])
        with self.assertRaises(RuntimeError):
            await cache.resolve(("question",), generate)
        self.assertEqual(await cache.resolve(("question",), generate), ("recovered", "MISS"))

    async def test_main_model_outage_uses_fallback(self):
        def unavailable(_):
            raise ServiceUnavailable("test outage")

        primary = RunnableLambda(unavailable)
        backup = RunnableLambda(lambda _: "fallback answer")
        with patch("backend.app.services.gemini._client", side_effect=[primary, backup]):
            self.assertEqual(await Gemini(0.2).ainvoke([]), "fallback answer")

    async def test_invalid_requests_do_not_trigger_fallback(self):
        def invalid(_):
            raise BadRequest("test invalid request")

        backup = Mock(return_value="unused")
        backup_runnable = RunnableLambda(lambda value: backup(value))
        with patch("backend.app.services.gemini._client", side_effect=[RunnableLambda(invalid), backup_runnable]):
            with self.assertRaises(BadRequest):
                await Gemini(0.2).ainvoke([])
        backup.assert_not_called()
