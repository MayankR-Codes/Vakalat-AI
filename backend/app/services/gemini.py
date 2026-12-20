"""Gemini client selection and bounded provider failover."""
from functools import lru_cache

from google.api_core.exceptions import DeadlineExceeded, NotFound, ServerError, TooManyRequests
from langchain_google_genai import ChatGoogleGenerativeAI

from ..config import GEMINI_FALLBACK_MODEL, GEMINI_MODEL, GEMINI_SMALL_MODEL, GOOGLE_API_KEY


RETRYABLE = (DeadlineExceeded, NotFound, ServerError, TooManyRequests, TimeoutError)


@lru_cache(maxsize=12)
def _client(model, temperature):
    return ChatGoogleGenerativeAI(
        model=model, google_api_key=GOOGLE_API_KEY, temperature=temperature,
        timeout=30, max_retries=1,
    )


class Gemini:
    def __init__(self, temperature: float, small: bool = False):
        order = (GEMINI_SMALL_MODEL, GEMINI_MODEL, GEMINI_FALLBACK_MODEL) if small else (
            GEMINI_MODEL, GEMINI_FALLBACK_MODEL,
        )
        self.clients = [_client(model, temperature) for model in dict.fromkeys(filter(None, order))]
        self.runnable = self._with_fallbacks(self.clients)

    @staticmethod
    def _with_fallbacks(clients):
        return clients[0].with_fallbacks(clients[1:], exceptions_to_handle=RETRYABLE)

    async def ainvoke(self, messages):
        return await self.runnable.ainvoke(messages)

    def invoke(self, messages):
        return self.runnable.invoke(messages)

    def bind_tools(self, tools):
        return self._with_fallbacks([client.bind_tools(tools) for client in self.clients])
