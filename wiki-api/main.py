"""Wiki API — lightweight FastAPI service for AI chat and document ingestion.

Endpoints
---------
GET  /chat     — SSE stream: Qdrant search → GPT answer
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
import os
import re
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncGenerator

from fastapi import FastAPI, HTTPException, Query, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

# ---------------------------------------------------------------------------
# Config (from environment)
# ---------------------------------------------------------------------------

OPENAI_API_KEY: str = os.environ.get("OPENAI_API_KEY", "")
QDRANT_URL: str = os.environ.get("QDRANT_URL", "http://qdrant:6333")
QDRANT_COLLECTION: str = os.environ.get("QDRANT_COLLECTION", "wiki")
WIKI_GIT_PATH: str = os.environ.get("WIKI_GIT_PATH", "/wiki-data/repository")
WIKI_AUTHOR_NAME: str = os.environ.get("WIKI_AUTHOR_NAME", "Wiki Bot")
WIKI_AUTHOR_EMAIL: str = os.environ.get("WIKI_AUTHOR_EMAIL", "wiki@example.com")
WIKI_EMBEDDING_MODEL: str = os.environ.get("WIKI_EMBEDDING_MODEL", "text-embedding-3-small")
OTTERWIKI_URL: str = os.environ.get("OTTERWIKI_URL", "http://otterwiki:80")

_CHAT_MODEL = "gpt-4o-mini"
_STRUCTURER_MODEL = "gpt-4o-mini"
_VECTOR_SIZE = 1536  # text-embedding-3-small
_MAX_SEARCH_RESULTS = 5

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
    """Stream an AI answer for the given question using Qdrant context."""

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
        # 1. Embed the question
        embedding = await asyncio.get_event_loop().run_in_executor(
            None, lambda: _embed_text(question)
        )

        # 2. Search Qdrant
        hits = await asyncio.get_event_loop().run_in_executor(
            None, lambda: _search_qdrant(embedding)
        )

        # 3. Emit sources
        sources = _hits_to_sources(hits, browser_url)
        if sources:
            yield _sse({"type": "sources", "sources": sources})

        # 4. Build context and stream GPT answer
        context = _hits_to_context(hits)
        async for token in _stream_gpt(question, context):
            yield _sse({"type": "token", "text": token})

        yield _sse({"type": "done"})

    except Exception as exc:
        yield _sse({"type": "error", "message": str(exc)})


def _embed_text(text: str) -> list[float]:
    from openai import OpenAI
    client = OpenAI(api_key=OPENAI_API_KEY)
    response = client.embeddings.create(input=[text], model=WIKI_EMBEDDING_MODEL)
    return response.data[0].embedding


def _search_qdrant(embedding: list[float]) -> list[Any]:
    from qdrant_client import QdrantClient
    qdrant = QdrantClient(url=QDRANT_URL)
    results = qdrant.search(
        collection_name=QDRANT_COLLECTION,
        query_vector=embedding,
        limit=_MAX_SEARCH_RESULTS,
        with_payload=True,
    )
    return results


def _hits_to_sources(hits: list[Any], browser_url: str) -> list[dict]:
    seen: set[str] = set()
    sources = []
    base = browser_url.rstrip("/")
    for hit in hits:
        payload = hit.payload or {}
        slug = payload.get("slug", "")
        title = payload.get("title") or slug
        if slug and slug not in seen:
            seen.add(slug)
            sources.append({"title": title, "slug": slug, "url": f"{base}/{slug}"})
    return sources


def _hits_to_context(hits: list[Any]) -> str:
    parts = []
    for i, hit in enumerate(hits, 1):
        payload = hit.payload or {}
        slug = payload.get("slug", "")
        chunk = payload.get("chunk_text", "")
        if chunk:
            parts.append(f"[{i}] {slug}:\n{chunk}")
    return "\n\n---\n\n".join(parts)


async def _stream_gpt(question: str, context: str) -> AsyncGenerator[str, None]:
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=OPENAI_API_KEY)

    system_prompt = (
        "You are a helpful wiki assistant. Answer the user's question based on the "
        "provided knowledge base context. Be concise and accurate. "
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
    OtterWiki git volume, and embeds content in Qdrant.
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

    # Step 6: Embed in Qdrant
    _ensure_qdrant_collection()
    base_meta = {"title": title, "category": category, "tags": tags, "source_name": source_name}
    _upsert_embeddings(slug, summary_md, base_meta)

    for entity in entities:
        entity_slug = entity.get("slug") or ""
        entity_content = entity.get("content_md") or ""
        if not entity_slug or not entity_content:
            continue
        _upsert_embeddings(entity_slug, entity_content, {
            **base_meta,
            "slug": entity_slug,
            "title": entity.get("title") or entity_slug,
            "parent_slug": slug,
        })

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
            raise RuntimeError(
                f"Git command failed: {' '.join(cmd)}\n{result.stderr}"
            )

    _run(["git", "add", "-A"])
    _run([
        "git", "commit",
        f"--author={WIKI_AUTHOR_NAME} <{WIKI_AUTHOR_EMAIL}>",
        "-m", message,
    ])


# ---------------------------------------------------------------------------
# Qdrant helpers
# ---------------------------------------------------------------------------

_MAX_CHUNK_CHARS = 500


def _split_chunks(text: str) -> list[str]:
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current = ""
    for para in paragraphs:
        if current and len(current) + len(para) + 2 > _MAX_CHUNK_CHARS:
            chunks.append(current)
            current = ""
        if len(para) > _MAX_CHUNK_CHARS:
            if current:
                chunks.append(current)
                current = ""
            for i in range(0, len(para), _MAX_CHUNK_CHARS):
                chunks.append(para[i:i + _MAX_CHUNK_CHARS])
        else:
            current = (current + "\n\n" + para).strip() if current else para
    if current:
        chunks.append(current)
    return chunks


def _slug_chunk_id(slug: str, chunk_index: int) -> str:
    name = f"{slug}:{chunk_index}"
    return str(uuid.uuid5(uuid.NAMESPACE_URL, name))


def _ensure_qdrant_collection() -> None:
    from qdrant_client import QdrantClient
    from qdrant_client.models import Distance, VectorParams

    qdrant = QdrantClient(url=QDRANT_URL)
    existing = [c.name for c in qdrant.get_collections().collections]
    if QDRANT_COLLECTION not in existing:
        qdrant.create_collection(
            collection_name=QDRANT_COLLECTION,
            vectors_config=VectorParams(size=_VECTOR_SIZE, distance=Distance.COSINE),
        )


def _upsert_embeddings(slug: str, content: str, metadata: dict) -> None:
    from openai import OpenAI
    from qdrant_client import QdrantClient
    from qdrant_client.models import PointStruct

    chunks = _split_chunks(content)
    if not chunks:
        return

    client = OpenAI(api_key=OPENAI_API_KEY)
    qdrant = QdrantClient(url=QDRANT_URL)

    response = client.embeddings.create(input=chunks, model=WIKI_EMBEDDING_MODEL)
    vectors = [item.embedding for item in response.data]

    points = [
        PointStruct(
            id=_slug_chunk_id(slug, i),
            vector=vector,
            payload={**metadata, "slug": slug, "chunk_index": i, "chunk_text": chunk},
        )
        for i, (chunk, vector) in enumerate(zip(chunks, vectors))
    ]

    qdrant.upsert(collection_name=QDRANT_COLLECTION, points=points)
