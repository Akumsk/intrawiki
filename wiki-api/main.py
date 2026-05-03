"""Wiki API — lightweight FastAPI service for AI chat and document ingestion.

Endpoints
---------
GET  /chat     — SSE stream: local LLM-Wiki search → GPT answer
                 Query params: q (str), browser_url (str, optional)
                 SSE events: sources, token, done, error

POST /ingest   — multipart upload (PDF / DOCX / Markdown)
                 Form fields: file (UploadFile), source_name (str, optional)
                 Returns: {"slug": "...", "otterwiki_url": "...", "pages_created": N}

GET  /health   — health check
"""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import math
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException, Query, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

# ---------------------------------------------------------------------------
# Config (from environment)
# ---------------------------------------------------------------------------

OPENAI_API_KEY: str = os.environ.get("OPENAI_API_KEY", "")
WIKI_GIT_PATH: str = os.environ.get("WIKI_GIT_PATH", "/wiki-data/repository")
WIKI_CONTEXT_PATH: str = os.environ.get("WIKI_CONTEXT_PATH", "/wiki-data/repository")
WIKI_LLM_CONTEXT_PATH: str = os.environ.get("WIKI_LLM_CONTEXT_PATH", "/wiki-data/llm-wiki")
WIKI_AUTHOR_NAME: str = os.environ.get("WIKI_AUTHOR_NAME", "Wiki Bot")
WIKI_AUTHOR_EMAIL: str = os.environ.get("WIKI_AUTHOR_EMAIL", "wiki@example.com")
OTTERWIKI_URL: str = os.environ.get("OTTERWIKI_URL", "http://otterwiki:80")

_CHAT_MODEL = "gpt-4o-mini"
_STRUCTURER_MODEL = "gpt-4o-mini"
_MAX_SEARCH_RESULTS = 5
_MAX_CONTEXT_CHARS = 12000
_MAX_SCAN_FILES = 2000

# ---------------------------------------------------------------------------
# Application
# ---------------------------------------------------------------------------

app = FastAPI(title="Wiki API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Chat endpoint — SSE
# ---------------------------------------------------------------------------

@app.get("/chat")
async def chat(
    q: str = Query(..., description="User question"),
    browser_url: str = Query("", description="Base URL for wiki links in sources"),
) -> StreamingResponse:
    """Stream an AI answer for the given question using local wiki context."""

    if not OPENAI_API_KEY:
        raise HTTPException(status_code=503, detail="OPENAI_API_KEY is not configured")

    return StreamingResponse(
        _chat_stream(q, browser_url),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


async def _chat_stream(question: str, browser_url: str) -> AsyncGenerator[str, None]:
    """Yield SSE-formatted events: sources → tokens → done / error."""

    def _sse(payload: dict) -> str:
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    try:
        # 1. Search local markdown knowledge layers
        hits = await asyncio.get_event_loop().run_in_executor(
            None, lambda: _search_local_context(question)
        )

        # 2. Emit sources
        sources = _hits_to_sources(hits, browser_url)
        if sources:
            yield _sse({"type": "sources", "sources": sources})

        # 3. Build context and stream GPT answer
        context = _hits_to_context(hits)
        async for token in _stream_gpt(question, context):
            yield _sse({"type": "token", "text": token})

        yield _sse({"type": "done"})

    except Exception as exc:
        yield _sse({"type": "error", "message": str(exc)})


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zA-Zа-яА-Я0-9]{2,}", text.lower())


def _extract_title(content: str, fallback: str) -> str:
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip() or fallback
    return fallback


def _collect_markdown_files() -> list[Path]:
    paths: list[Path] = []
    for root in (Path(WIKI_CONTEXT_PATH), Path(WIKI_LLM_CONTEXT_PATH)):
        if not root.exists() or not root.is_dir():
            continue
        for file_path in root.rglob("*.md"):
            paths.append(file_path)
            if len(paths) >= _MAX_SCAN_FILES:
                return paths
    return paths


def _path_to_slug(path: Path) -> str:
    repo_root = Path(WIKI_CONTEXT_PATH)
    try:
        rel = path.relative_to(repo_root)
    except ValueError:
        return ""
    return rel.with_suffix("").as_posix()


def _score_content(question_tokens: set[str], content: str) -> float:
    if not question_tokens:
        return 0.0
    content_tokens = _tokenize(content)
    if not content_tokens:
        return 0.0

    content_set = set(content_tokens)
    overlap = question_tokens.intersection(content_set)
    if not overlap:
        return 0.0

    # Length-normalized lexical relevance score.
    return len(overlap) / math.sqrt(len(content_set))


def _search_local_context(question: str) -> list[dict]:
    question_tokens = set(_tokenize(question))
    hits: list[dict] = []

    for file_path in _collect_markdown_files():
        try:
            text = file_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        score = _score_content(question_tokens, text)
        if score <= 0:
            continue

        title = _extract_title(text, file_path.stem.replace("-", " ").title())
        slug = _path_to_slug(file_path)
        hits.append(
            {
                "score": score,
                "slug": slug,
                "title": title,
                "content": text[:_MAX_CONTEXT_CHARS],
            }
        )

    hits.sort(key=lambda item: item["score"], reverse=True)
    return hits[:_MAX_SEARCH_RESULTS]


def _hits_to_sources(hits: list[dict], browser_url: str) -> list[dict]:
    seen: set[str] = set()
    sources = []
    base = browser_url.rstrip("/")
    for hit in hits:
        slug = hit.get("slug", "")
        title = hit.get("title") or slug
        if slug and slug not in seen:
            seen.add(slug)
            sources.append({"title": title, "slug": slug, "url": f"{base}/{slug}"})
    return sources


def _hits_to_context(hits: list[dict]) -> str:
    parts = []
    for i, hit in enumerate(hits, 1):
        slug = hit.get("slug", "")
        title = hit.get("title", "")
        chunk = hit.get("content", "")
        if chunk:
            label = slug or title or f"doc-{i}"
            parts.append(f"[{i}] {label}:\n{chunk}")
    return "\n\n---\n\n".join(parts)


async def _stream_gpt(question: str, context: str) -> AsyncGenerator[str, None]:
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=OPENAI_API_KEY)

    system_prompt = (
        "You are a helpful wiki assistant. Answer the user's question based on the "
        "provided LLM-Wiki context. Be concise and accurate. "
        "If the context does not contain the answer, say so clearly."
    )
    user_prompt = f"Context from the knowledge base:\n\n{context}\n\n---\n\nQuestion: {question}"

    stream = await client.chat.completions.create(
        model=_CHAT_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        stream=True,
        temperature=0.3,
    )

    async for chunk in stream:
        delta = chunk.choices[0].delta if chunk.choices else None
        if delta and delta.content:
            yield delta.content


# ---------------------------------------------------------------------------
# Ingest endpoint
# ---------------------------------------------------------------------------

@app.post("/ingest")
async def ingest(
    file: UploadFile = File(...),
    source_name: str = Form(""),
) -> dict:
    """Ingest a PDF, DOCX, or Markdown file into the wiki.

    Extracts text, structures it via LLM, writes Markdown pages to the
    OtterWiki git volume.
    """
    if not OPENAI_API_KEY:
        raise HTTPException(status_code=503, detail="OPENAI_API_KEY is not configured")

    filename = file.filename or "upload"
    content = await file.read()

    if not source_name:
        source_name = filename

    result = await asyncio.get_event_loop().run_in_executor(
        None,
        lambda: _run_ingest_pipeline(content, filename, source_name),
    )
    return result


def _run_ingest_pipeline(content: bytes, filename: str, source_name: str) -> dict:
    """Synchronous ingest pipeline: extract → structure → write → embed."""

    # Step 1: Extract text
    text = _extract_text(content, filename)

    # Step 2: Structure via LLM
    structured = _structure_document(text, source_name)

    slug: str = structured["slug"]
    title: str = structured["title"]
    tags: list[str] = structured["tags"]
    category: str = structured["category"]
    summary_md: str = structured["summary_md"]
    entities: list[dict] = structured["entities"]

    git_root = Path(WIKI_GIT_PATH)

    # Step 3: Write main page
    pages_created = 0
    _write_md_file(git_root, slug, summary_md)
    pages_created += 1

    # Step 4: Write entity sub-pages
    for entity in entities:
        entity_slug = entity.get("slug") or ""
        entity_content = entity.get("content_md") or ""
        if not entity_slug or not entity_content:
            continue
        _write_md_file(git_root / slug, entity_slug, entity_content)
        pages_created += 1

    # Step 5: Update index + log + commit
    _update_index(git_root, slug, title, tags, category)
    _append_log(git_root, slug, source_name, pages_created)
    _git_commit(git_root, f"wiki: add {slug} ({source_name})")

    otterwiki_url = f"{OTTERWIKI_URL.rstrip('/')}/{slug}"
    return {"slug": slug, "otterwiki_url": otterwiki_url, "pages_created": pages_created}


# ---------------------------------------------------------------------------
# Text extraction
# ---------------------------------------------------------------------------

def _extract_text(content: bytes, filename: str) -> str:
    fname_lower = filename.lower()
    if fname_lower.endswith(".pdf"):
        return _extract_pdf(content)
    if fname_lower.endswith(".docx"):
        return _extract_docx(content)
    return content.decode("utf-8", errors="replace")


def _extract_pdf(data: bytes) -> str:
    import fitz
    pages: list[str] = []
    with fitz.open(stream=data, filetype="pdf") as doc:
        for page in doc:
            pages.append(page.get_text())
    return "\n".join(pages)


def _extract_docx(data: bytes) -> str:
    from docx import Document
    doc = Document(io.BytesIO(data))
    return "\n".join(p.text for p in doc.paragraphs if p.text.strip())


# ---------------------------------------------------------------------------
# LLM structuring
# ---------------------------------------------------------------------------

_STRUCTURER_SYSTEM_PROMPT = """\
You are an expert knowledge-base editor implementing the LLM-Wiki pattern.

Given raw document text, produce a structured wiki page in JSON format.

Output a single JSON object with these exact keys:

{
  "slug": "<kebab-case-latin-page-name>",
  "title": "<Human Readable Title>",
  "tags": ["<tag1>", "<tag2>"],
  "category": "<one of: Policy | FAQ | Onboarding | Entity | General>",
  "summary_md": "<full markdown page content: H2 summary, key points bullet list, structured sections>",
  "entities": [
    {
      "slug": "<entity-kebab-slug>",
      "title": "<Entity Title>",
      "content_md": "<markdown content for this entity sub-page>"
    }
  ]
}

Rules:
- slug: lowercase Latin letters, digits, hyphens only. No spaces.
- title: concise human-readable title in the document's language.
- tags: 2-6 short lowercase tags relevant to the content.
- category: pick the single best fit from the allowed values.
- summary_md: well-structured Markdown with ## Summary, ## Key Points, and additional sections.
- entities: extract named entities that deserve their own sub-page. May be empty.
- Return ONLY valid JSON. No markdown code fences.
"""


def _structure_document(text: str, source_name: str) -> dict:
    from langchain_core.messages import HumanMessage, SystemMessage
    from langchain_core.output_parsers import JsonOutputParser
    from langchain_openai import ChatOpenAI

    llm = ChatOpenAI(
        api_key=OPENAI_API_KEY,
        model=_STRUCTURER_MODEL,
        temperature=0.2,
        max_tokens=4000,
    )
    chain = llm | JsonOutputParser()

    user_content = (
        f"Source document: {source_name}\n\n"
        "--- DOCUMENT TEXT START ---\n"
        f"{text[:20000]}\n"
        "--- DOCUMENT TEXT END ---\n\n"
        "Produce the JSON wiki page as instructed."
    )

    result = chain.invoke([
        SystemMessage(content=_STRUCTURER_SYSTEM_PROMPT),
        HumanMessage(content=user_content),
    ])

    if not isinstance(result, dict):
        raise ValueError(f"LLM returned unexpected type: {type(result)}")

    # Normalise
    slug = result.get("slug") or ""
    if not slug:
        slug = re.sub(r"[^a-z0-9]+", "-", source_name.lower()).strip("-") or "untitled"
    result["slug"] = slug
    result.setdefault("title", source_name)
    result.setdefault("tags", [])
    result.setdefault("category", "General")
    result.setdefault("summary_md", "")
    result.setdefault("entities", [])

    return result


# ---------------------------------------------------------------------------
# Git write helpers
# ---------------------------------------------------------------------------

def _write_md_file(directory: Path, slug: str, content: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{slug}.md").write_text(content, encoding="utf-8")


def _update_index(root: Path, slug: str, title: str, tags: list[str], category: str) -> None:
    index_path = root / "index.md"
    if not index_path.exists():
        index_path.write_text("# Wiki Index\n\n", encoding="utf-8")
    tags_str = ", ".join(f"`{t}`" for t in tags) if tags else ""
    entry = f"- [{title}]({slug}.md) — *{category}*"
    if tags_str:
        entry += f" — {tags_str}"
    entry += "\n"
    with index_path.open("a", encoding="utf-8") as f:
        f.write(entry)


def _append_log(root: Path, slug: str, source_name: str, page_count: int) -> None:
    log_path = root / "log.md"
    if not log_path.exists():
        log_path.write_text("# Wiki Ingestion Log\n\n", encoding="utf-8")
    ts = datetime.now(tz=timezone.utc).isoformat(timespec="seconds")
    entry = f"- `{ts}` | `{slug}` | source: `{source_name}` | pages: {page_count}\n"
    with log_path.open("a", encoding="utf-8") as f:
        f.write(entry)


def _git_commit(root: Path, message: str) -> None:
    def _run(cmd: list[str]) -> None:
        result = subprocess.run(cmd, cwd=str(root), capture_output=True, text=True)
        if result.returncode != 0:
            if "nothing to commit" in (result.stdout + result.stderr).lower():
                return
            raise RuntimeError(
                f"Git command failed: {' '.join(cmd)}\n{result.stderr}"
            )

    _run(["git", "add", "-A"])
    _run([
        "git", "commit",
        f"--author={WIKI_AUTHOR_NAME} <{WIKI_AUTHOR_EMAIL}>",
        "-m", message,
    ])
