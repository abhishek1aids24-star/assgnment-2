from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

import requests
from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.config import settings
from app.rag import RAGService
from app.storage import (
    add_event,
    create_request,
    get_request,
    init_db,
    list_events,
    list_requests,
    update_email_status,
    update_request_state,
)
from app.workflow import StudyMateWorkflow

app = FastAPI(
    title="StudyMate AI API",
    description="RAG-powered multi-agent study material and quiz generator.",
    version="1.0.0",
)

rag_service = RAGService()
workflow = StudyMateWorkflow(rag_service)


class GenerateRequest(BaseModel):
    topic: str = Field(min_length=3, max_length=240)
    num_questions: int = Field(default=5, ge=1, le=20)
    difficulty: str = Field(default="Intermediate", pattern="^(Easy|Intermediate|Hard)$")


class DecisionRequest(BaseModel):
    approved: bool
    teacher_name: str = Field(default="Teacher", max_length=100)
    comments: str = Field(default="", max_length=2000)
    exception_reason: str = Field(default="", max_length=2000)
    edited_output: str | None = Field(default=None, max_length=30000)


class EmailReceiptRequest(BaseModel):
    message_id: str = Field(min_length=1, max_length=500)


class N8NEventRequest(BaseModel):
    event_type: str = Field(min_length=2, max_length=100)
    details: dict[str, Any] = Field(default_factory=dict)
    request_id: str | None = None


@app.on_event("startup")
def startup() -> None:
    init_db()
    try:
        if rag_service._collection.count() == 0:
            stats = rag_service.reindex_directory()
            print(f"[StudyMate] Indexed sample documents: {stats}")
    except Exception as exc:
        print(f"[StudyMate] RAG index will be created on first request: {exc}")


@app.get("/api/health")
def health() -> dict[str, Any]:
    try:
        indexed_chunks = rag_service._collection.count()
    except Exception:
        indexed_chunks = 0
    return {
        "status": "ok",
        "app": "StudyMate AI",
        "rag_chunks": indexed_chunks,
        "demo_mode": settings.demo_mode,
        "a2a_agent_url": settings.a2a_agent_url,
        "n8n_generate_configured": bool(settings.n8n_generate_webhook_url),
        "n8n_approval_configured": bool(settings.n8n_approval_webhook_url),
        "test_inbox_configured": bool(settings.test_inbox_email),
    }


@app.post("/api/generate")
def generate(payload: GenerateRequest) -> dict[str, Any]:
    request_id = str(uuid.uuid4())
    try:
        state = workflow.start(
            request_id=request_id,
            topic=payload.topic.strip(),
            num_questions=payload.num_questions,
            difficulty=payload.difficulty,
        )
    except Exception as exc:
        add_event(request_id, "generation_failed", {"error": str(exc)})
        raise HTTPException(status_code=500, detail=f"Generation failed: {exc}") from exc

    state["status"] = "pending_approval"
    subject = f"StudyMate approved quiz - {request_id[:8]}"
    create_request(
        request_id=request_id,
        thread_id=request_id,
        topic=payload.topic.strip(),
        state=state,
        recipient=settings.test_inbox_email or None,
        email_subject=subject,
    )
    return {
        "request_id": request_id,
        "status": state["status"],
        "message": "Generation completed. Teacher approval is required before finalization.",
        "state": state,
    }


@app.get("/api/requests")
def requests_list(status: str | None = None, limit: int = 50) -> dict[str, Any]:
    return {"requests": list_requests(status=status, limit=max(1, min(limit, 100)))}


@app.get("/api/requests/{request_id}")
def request_detail(request_id: str) -> dict[str, Any]:
    record = get_request(request_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Request not found")
    record["events"] = list_events(request_id)
    return record


@app.post("/api/requests/{request_id}/decision")
def decide(request_id: str, payload: DecisionRequest) -> dict[str, Any]:
    record = get_request(request_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Request not found")
    if record["status"] != "pending_approval":
        raise HTTPException(status_code=409, detail=f"Request is not awaiting approval: {record['status']}")

    state = record["state"]
    flags = state.get("review_flags", [])
    specialist = state.get("specialist_review", {})
    has_conflict = bool(specialist.get("conflicts")) or bool(flags)
    if payload.approved and has_conflict and not payload.exception_reason.strip():
        raise HTTPException(
            status_code=422,
            detail="This request has missing evidence or review flags. Add an exception reason or reject it.",
        )

    decision = {
        "approved": payload.approved,
        "teacher_name": payload.teacher_name,
        "comments": payload.comments,
        "exception_reason": payload.exception_reason,
        "edited_output": payload.edited_output,
    }
    try:
        updated_state = workflow.resume(request_id, decision)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not resume approval workflow: {exc}") from exc

    updated_state["status"] = "approved" if payload.approved else "rejected"
    update_request_state(request_id, updated_state, updated_state["status"])
    add_event(
        request_id,
        "teacher_approved" if payload.approved else "teacher_rejected",
        {
            "teacher_name": payload.teacher_name,
            "comments": payload.comments,
            "exception_reason": payload.exception_reason,
        },
    )

    n8n_triggered = False
    n8n_error = None
    if payload.approved:
        if settings.n8n_approval_webhook_url:
            try:
                response = requests.post(
                    settings.n8n_approval_webhook_url,
                    json={"request_id": request_id},
                    timeout=90,
                )
                response.raise_for_status()
                n8n_triggered = True
                # The webhook responds only after its send + inbox-verification branch finishes.
                # Do not overwrite `verified_received` / `sent_not_verified` recorded by n8n.
                add_event(request_id, "n8n_approval_workflow_completed", {"http_status": response.status_code})
            except Exception as exc:
                n8n_error = str(exc)
                update_email_status(request_id, "n8n_trigger_failed")
        else:
            update_email_status(request_id, "n8n_not_configured")

    return {
        "request_id": request_id,
        "status": updated_state["status"],
        "n8n_triggered": n8n_triggered,
        "n8n_error": n8n_error,
        "message": "Decision recorded. Email is sent only by the configured n8n workflow." if payload.approved else "Request rejected; no email was sent.",
        "state": updated_state,
    }


@app.get("/api/requests/{request_id}/email-payload")
def email_payload(request_id: str) -> dict[str, Any]:
    record = get_request(request_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Request not found")
    if record["status"] != "approved":
        raise HTTPException(status_code=403, detail="Human approval is required before email delivery")
    recipient = settings.test_inbox_email or record.get("recipient")
    if not recipient:
        raise HTTPException(status_code=422, detail="Set TEST_INBOX_EMAIL in .env before sending email")
    state = record["state"]
    final_output = state.get("final_output") or state.get("quiz_markdown", "")
    citations = sorted({item.get("citation", "") for item in state.get("evidence", []) if item.get("citation")})
    source_block = "\n".join(f"- {citation}" for citation in citations) or "- No source passages were retrieved."
    body = (
        f"Hello,\n\nThe teacher-approved StudyMate quiz is below.\n\n"
        f"{final_output}\n\nSources retrieved by RAG:\n{source_block}\n\n"
        f"Approved by: {state.get('teacher_name', 'Teacher')}\n"
        f"Teacher comments: {state.get('teacher_comments', '')}\n"
        f"Exception reason: {state.get('exception_reason', '')}\n\nStudyMate AI"
    )
    return {
        "request_id": request_id,
        "approval_status": "approved",
        "email_to": recipient,
        "email_subject": record.get("email_subject") or f"StudyMate approved quiz - {request_id[:8]}",
        "email_body": body,
        "status": "ready_to_send",
    }


@app.post("/api/requests/{request_id}/email-receipt")
def email_receipt(request_id: str, payload: EmailReceiptRequest) -> dict[str, Any]:
    record = get_request(request_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Request not found")
    if record["status"] != "approved":
        raise HTTPException(status_code=403, detail="Cannot verify email for a non-approved request")
    update_email_status(request_id, "verified_received", payload.message_id)
    add_event(request_id, "email_receipt_verified", {"message_id": payload.message_id})
    return {"request_id": request_id, "email_status": "verified_received", "message_id": payload.message_id}


@app.post("/api/requests/{request_id}/email-sent")
def email_sent(request_id: str, payload: EmailReceiptRequest) -> dict[str, Any]:
    record = get_request(request_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Request not found")
    if record["status"] != "approved":
        raise HTTPException(status_code=403, detail="Cannot send email for a non-approved request")
    update_email_status(request_id, "sent_pending_verification", payload.message_id)
    return {"request_id": request_id, "email_status": "sent_pending_verification", "message_id": payload.message_id}


@app.post("/api/requests/{request_id}/email-unverified")
def email_unverified(request_id: str) -> dict[str, Any]:
    record = get_request(request_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Request not found")
    update_email_status(request_id, "sent_not_verified")
    return {"request_id": request_id, "email_status": "sent_not_verified"}


@app.post("/api/n8n/events")
def n8n_event(payload: N8NEventRequest) -> dict[str, Any]:
    add_event(payload.request_id, payload.event_type, payload.details)
    return {"logged": True, "event_type": payload.event_type}


@app.post("/api/documents")
async def upload_documents(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    allowed = {".pdf", ".md", ".txt"}
    saved: list[str] = []
    for upload in files:
        suffix = Path(upload.filename or "").suffix.lower()
        if suffix not in allowed:
            raise HTTPException(status_code=415, detail=f"Unsupported file type: {suffix}")
        content = await upload.read()
        if len(content) > 15 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Each document must be 15 MB or smaller")
        safe_name = Path(upload.filename or f"document{suffix}").name.replace("..", "_")
        destination = settings.documents_dir / safe_name
        destination.write_bytes(content)
        saved.append(safe_name)
    stats = rag_service.reindex_directory()
    add_event(None, "documents_uploaded_and_indexed", {"files": saved, **stats})
    return {"saved": saved, "index": stats}


@app.post("/api/documents/reindex")
def reindex_documents() -> dict[str, Any]:
    stats = rag_service.reindex_directory()
    add_event(None, "documents_reindexed", stats)
    return {"index": stats}
