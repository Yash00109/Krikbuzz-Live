import os
from pathlib import Path

import httpx
from dotenv import dotenv_values


class AIUnavailable(Exception):
    pass


def ai_setting(name: str, default: str = "") -> str:
    if name in os.environ:
        return os.environ[name]
    return dotenv_values(Path(__file__).resolve().parents[2] / ".env").get(name) or default


async def complete(system: str, prompt: str) -> str:
    provider = ai_setting("AI_PROVIDER")
    model = ai_setting("AI_MODEL", "openrouter/free" if provider == "openrouter" else "")
    if provider == "openrouter":
        if model != "openrouter/free" and not model.endswith(":free"):
            raise AIUnavailable("A free OpenRouter model is required")
        endpoint = "https://openrouter.ai/api/v1/chat/completions"
        key = ai_setting("OPENROUTER_API_KEY")
    elif provider == "compatible":
        endpoint = ai_setting("AI_BASE_URL").rstrip("/") + "/chat/completions"
        key = ai_setting("AI_API_KEY")
    else:
        raise AIUnavailable("AI provider is unconfigured")
    if not key or not model or not endpoint.startswith(("https://", "http://127.0.0.1:")):
        raise AIUnavailable("AI connection settings are incomplete")

    try:
        async with httpx.AsyncClient(timeout=8, follow_redirects=False) as client:
            response = await client.post(
                endpoint,
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "model": model, "temperature": 0, "max_tokens": 512,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                },
            )
            response.raise_for_status()
            content = response.json()["choices"][0]["message"]["content"]
            if isinstance(content, str) and content.strip():
                return content.strip()
    except httpx.HTTPStatusError as exc:
        raise AIUnavailable(f"Provider returned HTTP {exc.response.status_code}") from None
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError):
        raise AIUnavailable("Provider response unavailable") from None
    raise AIUnavailable("Provider returned no usable content")
