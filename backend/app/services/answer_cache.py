"""Bounded, per-worker response cache for private, signed-in text requests."""
import asyncio
from collections import OrderedDict
from time import monotonic

from ..config import ANSWER_CACHE_TTL_SECONDS


class AnswerCache:
    def __init__(self, ttl: int, capacity: int = 256):
        self.ttl = ttl
        self.capacity = capacity
        self.entries = OrderedDict()
        self.locks = [asyncio.Lock() for _ in range(64)]

    async def resolve(self, key, generate):
        if key is None or not self.ttl:
            return await generate(), "BYPASS"
        # Identical concurrent requests share the result. Locks have a fixed memory cost.
        async with self.locks[hash(key) % len(self.locks)]:
            entry = self.entries.pop(key, None)
            if entry and entry[0] > monotonic():
                self.entries[key] = entry
                return entry[1], "HIT"
            result = await generate()
            self.entries[key] = (monotonic() + self.ttl, result)
            if len(self.entries) > self.capacity:
                self.entries.popitem(last=False)
            return result, "MISS"


answer_cache = AnswerCache(ANSWER_CACHE_TTL_SECONDS)
