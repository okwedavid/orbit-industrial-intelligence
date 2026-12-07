"""ORBIT Intelligence API — documents + grounded assistant."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import DbSession, Principal, audit, current_principal, require
from app.db.models import Asset, AssistantFeedback, Document
from app.schemas.common import ORMModel, Page
from app.services import rag
from app.services.crud import paginate

router = APIRouter(tags=["intelligence"])


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    asset_id: uuid.UUID | None = None
    knowledge_source_id: uuid.UUID | None = None


class FeedbackIn(BaseModel):
    question: str
    answer: str
    citations: list[dict] = []
    rating: int = Field(ge=-1, le=1)
    comment: str | None = None
    mode: str = "extractive"


class DocOut(ORMModel):
    id: uuid.UUID
    title: str
    filename: str
    status: str
    pages: int | None
    ocr_used: bool
    asset_id: uuid.UUID | None
    embedding_model: str | None
    indexing_error: str | None
    is_demo: bool


@router.get("/documents", response_model=Page[DocOut])
def list_documents(db: DbSession, p: Annotated[Principal, Depends(current_principal)], page: int = 1, page_size: int = 50):
    stmt = select(Document).where(Document.organisation_id == p.organisation_id).order_by(Document.created_at.desc())
    rows, total = paginate(db, stmt, None, page, page_size)
    return Page(items=[DocOut.model_validate(r) for r in rows], total=total, page=page, page_size=page_size)


@router.post("/documents", response_model=DocOut, status_code=201, summary="Upload and index a maintenance document")
def upload_document(
    request: Request,
    db: DbSession,
    p: Annotated[Principal, Depends(require("document:write"))],
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form()],
    asset_id: Annotated[uuid.UUID | None, Form()] = None,
    knowledge_source_id: Annotated[uuid.UUID | None, Form()] = None,
):
    content = file.file.read()
    if asset_id and db.scalar(select(Asset).where(Asset.id == asset_id, Asset.organisation_id == p.organisation_id)) is None:
        raise HTTPException(404, "Asset not found")
    try:
        doc = rag.ingest_document(
            db, p.organisation_id, title, file.filename or "document", content, file.content_type,
            asset_id, knowledge_source_id, p.user.id,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    audit(db, p, "document.upload", "document", str(doc.id), {"title": title, "status": doc.status}, request)
    return DocOut.model_validate(doc)


@router.post("/assistant/ask", summary="Ask a grounded question (retrieval + citations)")
def ask(body: AskIn, db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    if body.asset_id and db.scalar(select(Asset).where(Asset.id == body.asset_id, Asset.organisation_id == p.organisation_id)) is None:
        raise HTTPException(404, "Asset not found")
    return rag.answer(db, p.organisation_id, body.question, body.asset_id, body.knowledge_source_id)


@router.post("/assistant/feedback", status_code=201)
def feedback(body: FeedbackIn, db: DbSession, p: Annotated[Principal, Depends(current_principal)]):
    db.add(AssistantFeedback(
        organisation_id=p.organisation_id, user_id=p.user.id, question=body.question, answer=body.answer,
        citations=body.citations, rating=body.rating, comment=body.comment, mode=body.mode,
    ))
    db.commit()
    return {"detail": "Feedback recorded"}


@router.get("/assistant/suggestions", summary="Contextual starter questions built from live records")
def suggestions(db: DbSession, p: Annotated[Principal, Depends(current_principal)]):

    out = [
        "Summarise the open anomalies and what I should check first.",
        "Which machines have unresolved high-severity anomalies?",
        "What do the uploaded procedures say about bearing inspection intervals?",
    ]
    asset = db.scalar(select(Asset).where(Asset.organisation_id == p.organisation_id).order_by(Asset.name))
    if asset:
        out.insert(0, f"Summarise the last maintenance interventions for {asset.name}.")
    return {"suggestions": out[:5]}
