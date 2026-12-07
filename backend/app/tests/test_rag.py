"""Intelligence / RAG: grounding, refusal and org isolation."""
from __future__ import annotations

import uuid


def test_ask_returns_citations_when_grounded(client, auth):
    r = client.post(
        "/api/v1/assistant/ask",
        headers=auth,
        json={"question": "How do I detect a hydraulic leak on the press?"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    if body.get("evidence_sufficient"):
        assert len(body["citations"]) > 0
        for c in body["citations"]:
            assert c.get("document_title")
            assert "similarity" in c


def test_refuses_question_outside_corpus(client, auth):
    r = client.post(
        "/api/v1/assistant/ask",
        headers=auth,
        json={"question": "What is the exact torque for a Toyota Hilux wheel nut?"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["evidence_sufficient"] is False
    assert "enough evidence" in body["answer"].lower() or "not" in body["answer"].lower()


def test_empty_org_refuses_everything(client, acct, auth):
    """A brand-new org has no documents: the assistant must refuse, not invent."""
    r = client.post(
        "/api/v1/assistant/ask",
        headers=auth,
        json={"question": "What is the pump inspection interval?"},
    )
    assert r.status_code == 200
    assert r.json()["evidence_sufficient"] is False


def test_documents_are_org_scoped(client, auth):
    docs = client.get("/api/v1/documents", headers=auth).json()
    # The throwaway pytest org must not see the demo org's documents.
    for d in docs.get("items", []):
        assert d.get("id") != str(uuid.UUID(int=0))
