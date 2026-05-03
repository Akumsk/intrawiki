"""
title: Wiki AI Agent
author: wiki-stack
version: 0.1.0
description: AI assistant that answers questions from your OtterWiki knowledge base.
  Connects to wiki-api (SSE streaming) and returns sourced answers.
"""
from __future__ import annotations

import json
from typing import AsyncGenerator

import aiohttp
from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Welcome message
# ---------------------------------------------------------------------------

_WELCOME_TEXT = """\
**Wiki AI Assistant**

I can answer questions based on your knowledge base. Ask me anything!
"""

# ---------------------------------------------------------------------------
# Pipe
# ---------------------------------------------------------------------------


class Pipe:
    class Valves(BaseModel):
        wiki_api_url: str = Field(
            default="http://wiki-api:8000/chat",
            description="URL of the wiki-api /chat SSE endpoint.",
        )
        wiki_browser_url: str = Field(
            default="http://localhost:8080",
            description="Public URL of OtterWiki — used in source links.",
        )
        timeout_seconds: int = Field(
            default=120,
            description="Request timeout in seconds.",
        )

    def __init__(self) -> None:
        self.valves = self.Valves()
        self.name = "Wiki AI Agent"

    async def pipe(
        self,
        body: dict,
        __user__: dict | None = None,
        __event_emitter__=None,
    ) -> AsyncGenerator[str, None]:
        # OpenWebUI auxiliary tasks (title generation, tags) — skip
        if body.get("metadata", {}).get("task"):
            yield ""
            return

        question = _extract_last_message(body)

        if not question.strip():
            yield _WELCOME_TEXT
            return

        timeout = aiohttp.ClientTimeout(total=self.valves.timeout_seconds)
        params = {
            "q": question,
            "browser_url": self.valves.wiki_browser_url,
        }

        sources_emitted = False

        try:
            async for event in _stream_sse_get(
                url=self.valves.wiki_api_url,
                params=params,
                timeout=timeout,
            ):
                event_type = event.get("type")

                if event_type == "sources":
                    sources = event.get("sources", [])
                    if sources and not sources_emitted:
                        sources_emitted = True
                        lines = ["**Sources:**"]
                        for src in sources:
                            title = src.get("title") or src.get("slug", "")
                            url = src.get("url", "")
                            lines.append(f"- [{title}]({url})")
                        lines.append("")
                        yield "\n".join(lines) + "\n\n"

                elif event_type == "token":
                    text = event.get("text", "")
                    if text:
                        yield text

                elif event_type == "done":
                    pass

                elif event_type == "error":
                    msg = event.get("message", "Unknown error")
                    yield f"\nError: {msg}\n"

        except Exception as exc:
            yield f"\nError connecting to Wiki API: {exc}\n"


# ---------------------------------------------------------------------------
# SSE streaming helper (GET)
# ---------------------------------------------------------------------------

async def _stream_sse_get(
    url: str,
    params: dict,
    timeout: aiohttp.ClientTimeout,
) -> AsyncGenerator[dict, None]:
    """Stream SSE events from a GET endpoint."""
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.get(url, params=params) as resp:
            if resp.status != 200:
                body = await resp.text()
                try:
                    detail = json.loads(body).get("detail", body)
                except Exception:
                    detail = body
                yield {"type": "error", "message": str(detail)}
                return
            async for raw_line in resp.content:
                line = raw_line.decode("utf-8").strip()
                if line.startswith("data: "):
                    try:
                        yield json.loads(line[6:])
                    except Exception:
                        pass


# ---------------------------------------------------------------------------
# Message extraction helper
# ---------------------------------------------------------------------------

def _extract_last_message(body: dict) -> str:
    """Return the text of the last user message."""
    for msg in reversed(body.get("messages", [])):
        if msg.get("role") == "user":
            content = msg.get("content", "")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        return part.get("text", "")
    return ""
