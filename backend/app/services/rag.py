"""ORBIT Intelligence — document ingestion, retrieval and grounded answering.

Grounding contract:
  * Answers are assembled ONLY from retrieved chunks; every sentence group is
    attributed to a cited chunk (document, page).
  * If the best retrieval similarity is below `assistant_min_similarity`, the
    assistant refuses and says evidence is insufficient.
  * The extractive provider (default, offline) never invents text: replies are
    verbatim quotes + structural notes.
  * The OpenAI provider (optional) is given a strict system prompt that permits
    only citation-grounded statements and mandates refusal otherwise.
"""
from __future__ import annotations

import hashlib
import io
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Anomaly, Asset, Document, DocumentChunk, Inspection, MaintenanceTask
from app.ml.embeddings import IdfHashingEmbedder, get_embedder

CHUNK_SIZE = 900
CHUNK_OVERLAP = 150
SAFETY_SYSTEM = (
    "You are ORBIT Intelligence, a maintenance knowledge assistant. Answer ONLY using the numbered sources provided. "
    "Every factual claim must cite a source as [n]. If the sources do not contain the answer, reply exactly: "
    "'The available documents do not contain enough evidence to answer this question.' Never invent specifications, "
    "torque values, intervals or safety procedures. Never instruct the user to bypass safety systems or to control "
    "machinery automatically; recommend that a qualified person verifies and signs off all work."
)


# ---------------------------------------------------------------------------
# Extraction & chunking
# ---------------------------------------------------------------------------
def extract_text(content: bytes, filename: str, mime: str | None) -> tuple[str, dict]:
    name = filename.lower()
    meta: dict[str, Any] = {"ocr_used": False, "pages": None}
    if name.endswith(".pdf") or (mime or "").endswith("pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content))
        meta["pages"] = len(reader.pages)
        pages = []
        for i, page in enumerate(reader.pages):
            t = page.extract_text() or ""
            # Keep page markers so citations can resolve to a page.
            pages.append(f"[[page:{i + 1}]]\n{t}")
        text_out = "\n".join(pages)
        if len(re.sub(r"\[\[page:\d+\]\]", "", text_out).strip()) < 40:
            raise ValueError(
                "PDF contains no extractable text layer. Scanned documents require OCR; "
                "install Tesseract and enable OCR, or upload a text-based PDF."
            )
        return text_out, meta
    if name.endswith((".txt", ".md", ".csv")) or (mime or "").startswith("text/"):
        return content.decode("utf-8", errors="replace"), meta
    raise ValueError("Unsupported document type. Supported: PDF (text layer), TXT, MD, CSV.")


def chunk_text(text_out: str) -> list[dict]:
    """Paragraph-aware sliding window; keeps page number for citation."""
    page = None
    chunks: list[dict] = []
    buf, buf_page = "", page
    paragraphs = text_out.split("\n\n")
    for para in paragraphs:
        for m in re.finditer(r"\[\[page:(\d+)\]\]", para):
            page = int(m.group(1))
        para_clean = re.sub(r"\[\[page:\d+\]\]", "", para).strip()
        if not para_clean:
            continue
        if len(buf) + len(para_clean) > CHUNK_SIZE and buf:
            chunks.append({"content": buf.strip(), "page": buf_page})
            tail = buf[-CHUNK_OVERLAP:] if len(buf) > CHUNK_OVERLAP else ""
            buf = (tail + "\n\n" + para_clean)
            buf_page = page
        else:
            if not buf:
                buf_page = page
            buf = (buf + "\n\n" + para_clean) if buf else para_clean
    if buf.strip():
        chunks.append({"content": buf.strip(), "page": buf_page})
    return chunks


# ---------------------------------------------------------------------------
# Ingestion
# ---------------------------------------------------------------------------
def ingest_document(
    db: Session,
    organisation_id: uuid.UUID,
    title: str,
    filename: str,
    content: bytes,
    mime: str | None,
    asset_id: uuid.UUID | None,
    knowledge_source_id: uuid.UUID | None,
    user_id: uuid.UUID | None,
    is_demo: bool = False,
) -> Document:
    if len(content) > settings.max_upload_document_mb * 1024 * 1024:
        raise ValueError(f"Document exceeds {settings.max_upload_document_mb} MB limit")
    checksum = hashlib.sha256(content).hexdigest()
    dup = db.scalar(select(Document).where(Document.organisation_id == organisation_id, Document.checksum == checksum))
    if dup is not None:
        raise ValueError(f"Identical document already ingested (id {dup.id})")
    doc_dir = Path(settings.storage_root) / "documents" / str(organisation_id)
    doc_dir.mkdir(parents=True, exist_ok=True)
    doc_id = uuid.uuid4()
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", filename)[-120:]
    path = doc_dir / f"{doc_id}-{safe_name}"
    path.write_bytes(content)

    doc = Document(
        id=doc_id, organisation_id=organisation_id, title=title, filename=filename, storage_path=str(path),
        checksum=checksum, mime_type=mime or "application/octet-stream", asset_id=asset_id,
        knowledge_source_id=knowledge_source_id, uploaded_by=user_id, is_demo=is_demo, status="pending",
    )
    db.add(doc)
    db.flush()
    try:
        text_out, meta = extract_text(content, filename, mime)
        chunks = chunk_text(text_out)
        if not chunks:
            raise ValueError("No extractable content found in document")
        embedder = get_embedder(settings.llm_provider if settings.llm_provider == "openai" else "extractive", settings.openai_api_key)
        doc.ocr_used = meta["ocr_used"]
        doc.pages = meta["pages"]
        doc.embedding_model = embedder.name
        for i, ch in enumerate(chunks):
            vec = embedder.embed(ch["content"])
            db.add(DocumentChunk(
                organisation_id=organisation_id, document_id=doc_id, chunk_index=i, content=ch["content"],
                page=ch["page"], token_count=len(ch["content"]) // 4, embedding=vec,
            ))
        doc.status = "indexed"
        db.flush()
        _reembed_corpus(db, organisation_id)
    except ValueError as exc:
        doc.status = "failed"
        doc.indexing_error = str(exc)
    db.commit()
    return doc


# ---------------------------------------------------------------------------
# Retrieval
# ---------------------------------------------------------------------------
def _reembed_corpus(db: Session, organisation_id: uuid.UUID) -> None:
    """Rebuild the IDF table from the org's chunks and re-embed them all.

    Embeddings depend on corpus IDF, so every ingestion invalidates them. For
    small/medium maintenance libraries (<~2k chunks) this is fast; the upgrade
    path to a learned embedding model is documented in docs/architecture.md.
    """
    from sqlalchemy import update

    from app.db.models import Document as Doc
    from app.db.models import DocumentChunk

    rows = db.execute(
        select(DocumentChunk.id, DocumentChunk.content)
        .join(Doc, Doc.id == DocumentChunk.document_id)
        .where(Doc.organisation_id == organisation_id, Doc.status == "indexed")
    ).all()
    if not rows:
        return
    idf = IdfHashingEmbedder.fit_idf([r[1] for r in rows])
    emb = IdfHashingEmbedder(idf)
    for chunk_id, content in rows:
        db.execute(update(DocumentChunk).where(DocumentChunk.id == chunk_id).values(embedding=emb.embed(content)))
    db.flush()


def retrieve(
    db: Session,
    organisation_id: uuid.UUID,
    question: str,
    asset_id: uuid.UUID | None = None,
    knowledge_source_id: uuid.UUID | None = None,
    top_k: int | None = None,
) -> list[dict]:
    embedder = get_embedder(settings.llm_provider if settings.llm_provider == "openai" else "extractive", settings.openai_api_key)
    qvec = embedder.embed(question)
    k = top_k or settings.assistant_top_k
    sql = text("""
        SELECT dc.id, dc.content, dc.page, dc.document_id, d.title, d.filename,
               1 - (dc.embedding <=> CAST(:qvec AS vector)) AS similarity
        FROM document_chunks dc
        JOIN documents d ON d.id = dc.document_id
        WHERE dc.organisation_id = CAST(:org AS uuid)
          AND d.status = 'indexed'
          AND (CAST(:asset_id AS uuid) IS NULL OR d.asset_id IS NULL OR d.asset_id = CAST(:asset_id AS uuid))
          AND (CAST(:ks_id AS uuid) IS NULL OR d.knowledge_source_id = CAST(:ks_id AS uuid))
        ORDER BY dc.embedding <=> CAST(:qvec AS vector)
        LIMIT CAST(:k AS integer)
    """)
    import json

    rows = db.execute(sql, {
        "qvec": json.dumps(qvec), "org": organisation_id, "asset_id": asset_id, "ks_id": knowledge_source_id, "k": k,
    }).all()
    return [
        {
            "chunk_id": str(r[0]), "content": r[1], "page": r[2], "document_id": str(r[3]),
            "document_title": r[4], "filename": r[5], "similarity": round(float(r[6]), 4),
        }
        for r in rows
    ]


def _ops_context(db: Session, organisation_id: uuid.UUID, asset_id: uuid.UUID | None) -> list[dict]:
    """Structured org data (inspections/anomalies/tasks) presented as platform facts, not documents."""
    facts: list[dict] = []
    aq = select(Asset).where(Asset.organisation_id == organisation_id)
    if asset_id:
        aq = aq.where(Asset.id == asset_id)
    assets = db.scalars(aq).all()
    asset_map = {a.id: a for a in assets}
    if assets:
        ids = list(asset_map)
        for an in db.scalars(select(Anomaly).where(Anomaly.organisation_id == organisation_id, Anomaly.asset_id.in_(ids), Anomaly.status == "open").order_by(Anomaly.detected_at.desc()).limit(8)).all():
            top = an.contributors[0]["channel"] if an.contributors else "n/a"
            facts.append({"type": "anomaly", "text": f"{asset_map[an.asset_id].name} ({asset_map[an.asset_id].asset_tag}) has an open {an.severity} anomaly detected {an.detected_at.date().isoformat()}; leading signal: {top}; anomaly score {an.score:.2f}."})
        for insp in db.scalars(select(Inspection).where(Inspection.organisation_id == organisation_id, Inspection.asset_id.in_(ids), Inspection.status == "open", Inspection.decision.in_(["fail", "review"])).order_by(Inspection.created_at.desc()).limit(8)).all():
            facts.append({"type": "inspection", "text": f"Inspection {insp.id} on {asset_map[insp.asset_id].name} was flagged {insp.decision} ({insp.top_label}, score {insp.top_score:.2f}) on {insp.created_at.date().isoformat()}."})
        for t in db.scalars(select(MaintenanceTask).where(MaintenanceTask.organisation_id == organisation_id, MaintenanceTask.asset_id.in_(ids)).order_by(MaintenanceTask.created_at.desc()).limit(8)).all():
            facts.append({"type": "task", "text": f"Task {t.ref} '{t.title}' for {asset_map[t.asset_id].name} is {t.status} (priority {t.priority})."})
    return facts


# ---------------------------------------------------------------------------
# Answering
# ---------------------------------------------------------------------------
def answer(
    db: Session,
    organisation_id: uuid.UUID,
    question: str,
    asset_id: uuid.UUID | None = None,
    knowledge_source_id: uuid.UUID | None = None,
) -> dict:
    t0 = datetime.now(UTC)
    chunks = retrieve(db, organisation_id, question, asset_id, knowledge_source_id)
    ops = _ops_context(db, organisation_id, asset_id)

    best_sim = chunks[0]["similarity"] if chunks else 0.0
    evidence_sufficient = best_sim >= settings.assistant_min_similarity and bool(chunks)

    # Operations questions ("which machines...") are answered from structured data.
    q_low = question.lower()
    ops_relevant = any(k in q_low for k in ("anomal", "task", "inspection", "finding", "vibration", "overdue", "work order", "open", "unresolved"))

    citations = [
        {
            "n": i + 1, "chunk_id": c["chunk_id"], "document_id": c["document_id"],
            "document_title": c["document_title"], "page": c["page"], "similarity": c["similarity"],
            "excerpt": c["content"][:280] + ("…" if len(c["content"]) > 280 else ""),
        }
        for i, c in enumerate(chunks)
        if c["similarity"] >= max(settings.assistant_min_similarity - 0.05, 0.1)
    ]

    if settings.llm_provider == "openai" and settings.openai_api_key and (evidence_sufficient or ops_relevant):
        reply = _answer_openai(question, chunks, ops)
        mode = f"openai:{settings.openai_model}"
    else:
        reply = _answer_extractive(question, chunks if evidence_sufficient else [], ops if ops_relevant else [], evidence_sufficient)
        mode = "extractive"

    return {
        "answer": reply,
        "mode": mode,
        "evidence_sufficient": evidence_sufficient,
        "best_similarity": round(best_sim, 4),
        "citations": citations,
        "ops_facts": ops if ops_relevant else [],
        "retrieval_ms": int((datetime.now(UTC) - t0).total_seconds() * 1000),
        "limitations": (
            "Answers are limited to the documents uploaded for this organisation and the platform's own records. "
            "Verify all maintenance actions against the approved manual and site procedures."
        ),
    }


def _answer_extractive(question: str, chunks: list[dict], ops: list[dict], evidence_sufficient: bool) -> str:
    """Deterministic grounded answer: verbatim source passages + platform facts."""
    parts: list[str] = []
    if ops:
        parts.append("**From ORBIT records**")
        parts.extend(f"- {o['text']}" for o in ops[:8])
    if evidence_sufficient and chunks:
        parts.append("**From indexed documents**")
        for i, c in enumerate(chunks, start=1):
            snippet = re.sub(r"\s+", " ", c["content"]).strip()
            if len(snippet) > 420:
                snippet = snippet[:420].rsplit(" ", 1)[0] + "…"
            parts.append(f"- [{i}] {c['document_title']}"
                         + (f" (p.{c['page']})" if c.get("page") else "")
                         + f": \u201c{snippet}\u201d")
    if not parts:
        return ("The available documents do not contain enough evidence to answer this question. "
                "Upload the relevant manual, procedure or specification, or ask about records ORBIT already holds "
                "(inspections, anomalies, maintenance tasks).")
    if not evidence_sufficient and not ops:
        return ("The available documents do not contain enough evidence to answer this question. "
                "Try naming the machine model or uploading its manual.")
    if evidence_sufficient and not chunks:
        pass
    if not evidence_sufficient:
        parts.append("\n_No sufficiently relevant document passage was found for the document part of this question; "
                     "only platform records are shown._")
    return "\n".join(parts)


def _answer_openai(question: str, chunks: list[dict], ops: list[dict]) -> str:
    import json
    import urllib.request

    if not chunks and not ops:
        return "The available documents do not contain enough evidence to answer this question."
    sources = "\n\n".join(
        f"[{i + 1}] {c['document_title']}" + (f" (page {c['page']})" if c.get("page") else "") + f"\n{c['content']}"
        for i, c in enumerate(chunks)
    )
    ops_text = "\n".join(f"- {o['text']}" for o in ops)
    user = f"SOURCES:\n{sources}\n\nPLATFORM RECORDS:\n{ops_text}\n\nQUESTION: {question}"
    body = {
        "model": settings.openai_model,
        "temperature": 0.0,
        "messages": [{"role": "system", "content": SAFETY_SYSTEM}, {"role": "user", "content": user}],
    }
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions", data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:  # noqa: S310
            return json.loads(resp.read())["choices"][0]["message"]["content"]
    except Exception:
        return _answer_extractive(question, chunks, ops, bool(chunks))
