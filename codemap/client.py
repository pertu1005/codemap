"""MiMo API client (OpenAI-compatible) — async wrapper used by all agents."""

import time
from typing import Optional
from openai import AsyncOpenAI


class MiMoClient:
    """Async client wrapping the OpenAI-compatible MiMo API."""

    def __init__(self, api_key: str, base_url: str, model: str):
        self.model = model
        self.client = AsyncOpenAI(
            api_key=api_key or "demo-key",
            base_url=base_url,
            timeout=180.0,
            max_retries=2,
        )

    async def chat(
        self,
        messages: list[dict],
        temperature: float = 0.3,
        max_tokens: int = 4096,
        system: Optional[str] = None,
        response_format: Optional[dict] = None,
    ) -> dict:
        """Single chat completion. Returns dict with content, tokens, elapsed."""
        if system:
            messages = [{"role": "system", "content": system}] + messages

        kwargs = dict(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        if response_format:
            kwargs["response_format"] = response_format

        start = time.time()
        try:
            resp = await self.client.chat.completions.create(**kwargs)
            elapsed = time.time() - start
            usage = resp.usage
            return {
                "content": resp.choices[0].message.content,
                "tokens": {
                    "prompt": usage.prompt_tokens if usage else 0,
                    "completion": usage.completion_tokens if usage else 0,
                    "total": usage.total_tokens if usage else 0,
                },
                "elapsed_seconds": round(elapsed, 2),
                "model": self.model,
            }
        except Exception as e:
            return {
                "content": None,
                "error": str(e),
                "tokens": {"prompt": 0, "completion": 0, "total": 0},
                "elapsed_seconds": round(time.time() - start, 2),
                "model": self.model,
            }
