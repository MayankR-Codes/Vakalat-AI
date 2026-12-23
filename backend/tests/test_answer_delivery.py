import asyncio
import unittest
from unittest.mock import AsyncMock, Mock, patch

from google.api_core.exceptions import BadRequest, ServiceUnavailable
from fastapi import HTTPException, Response
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from backend.app.api.v1.offense import identify_offense
from backend.app.chains.offense_chains import OffenseChain
from backend.app.models.offense import OffenseIdentifyRequest
from backend.app.services.answer_cache import AnswerCache
from backend.app.services.gemini import Gemini


class AnswerDeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_offense_accepts_string_and_gemini_content_blocks(self):
        payload = '{"primary_offense":"Snatching","primary_act":"BNS"}'
        request = OffenseIdentifyRequest(query="Someone grabbed my bag and ran.")
        for content in (
            payload,
            [{"type": "thinking", "thinking": "Internal model output."}, payload[:20],
             {"type": "text", "text": payload[20:]}],
        ):
            with self.subTest(content_type=type(content).__name__):
                chain = OffenseChain.__new__(OffenseChain)
                chain.llm = Mock(ainvoke=AsyncMock(return_value=AIMessage(content=content)))
                chain._retrieve_context = Mock(return_value=("", []))
                with patch("backend.app.api.v1.offense.get_offense_chain", return_value=chain):
                    result = await identify_offense(request, Response(), current_user=None, db=None)
                self.assertEqual(result.primary_offense, "Snatching")

    async def test_offense_returns_retryable_error_for_unreadable_output(self):
        request = OffenseIdentifyRequest(query="Someone grabbed my bag and ran.")
        for content in ('Invalid JSON', '[]', [{"type": "thinking", "thinking": "No answer."}]):
            chain = OffenseChain.__new__(OffenseChain)
            chain.llm = Mock(ainvoke=AsyncMock(return_value=AIMessage(content=content)))
            chain._retrieve_context = Mock(return_value=("", []))
            with patch("backend.app.api.v1.offense.get_offense_chain", return_value=chain):
                with self.assertRaises(HTTPException) as raised:
                    await identify_offense(request, Response(), current_user=None, db=None)
            self.assertEqual(raised.exception.status_code, 502)
            self.assertIn("retry", raised.exception.detail)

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
