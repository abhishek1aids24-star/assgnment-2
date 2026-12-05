from __future__ import annotations

import json
import uuid
from typing import Any

import requests
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.config import settings

app = FastAPI(title="StudyMate A2A Subject Specialist", version="1.0.0")


@app.get("/.well-known/agent-card.json")
@app.get("/.well-known/agent.json")
async def agent_card() -> dict[str, Any]:
    return {
        "name": "StudyMate Subject Specialist",
        "description": "Remote academic specialist that checks retrieved study passages for evidence gaps and contradictions.",
        "supportedInterfaces": [
            {
                "url": "http://127.0.0.1:9001/a2a",
                "protocolBinding": "JSONRPC",
                "protocolVersion": "1.0",
            }
        ],
        "version": "1.0.0",
        "capabilities": {"streaming": False, "pushNotifications": False},
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain"],
        "skills": [
            {
                "id": "evidence-audit",
                "name": "Evidence and conflict audit",
                "description": "Checks retrieved academic passages for relevance, contradictions, and missing support.",
                "tags": ["RAG", "academic-review", "conflict-detection"],
                "examples": ["Check these passages for contradictions and unsupported facts."],
            }
        ],
    }


def _fallback_review(payload: dict[str, Any]) -> dict[str, Any]:
    evidence = payload.get("evidence", [])
    joined = "\n".join(str(item.get("text", "")) for item in evidence).lower()
    explicit = any(marker in joined for marker in ("intentional conflict", "conflict demo", "deliberate conflict test", "unreviewed handout"))
    conflicting_key = ("primary key" in joined and "null" in joined and
                       ("cannot contain null" in joined or "must not contain null" in joined or "cannot be null" in joined) and
                       ("may contain null" in joined or "can contain null" in joined))
    conflicts = []
    if explicit or conflicting_key:
        conflicts.append(
            "The retrieved notes contain inconsistent statements about whether a primary key may contain NULL. "
            "Do not generate a question from this disputed claim; ask the teacher to resolve the source conflict."
        )
    return {
        "specialist": "Subject Specialist",
        "evidence_sufficient": bool(evidence),
        "conflicts": conflicts,
        "recommendations": [
            "Use only claims directly supported by one or more retrieved passages.",
            "Preserve source and page/section citations on every quiz item.",
        ],
        "summary": "No explicit conflict detected." if not conflicts else "A source conflict was detected and must be escalated.",
        "mode": "local-rules",
    }


def _llm_review(payload: dict[str, Any]) -> dict[str, Any]:
    # Deterministic checks are merged with the LLM result so a known contradiction in
    # the supplied training documents is never hidden by a model's false negative.
    fallback = _fallback_review(payload)
    if not settings.groq_api_key:
        return fallback
    prompt = (
        "You are a subject specialist in a separate service. Inspect the retrieved evidence, not outside sources. "
        "Identify contradictory statements, missing evidence and whether the passages can support quiz generation. "
        "Respond as JSON only with keys evidence_sufficient (boolean), conflicts (array of strings), "
        "recommendations (array of strings), summary (string).\n\n"
        + json.dumps(payload, ensure_ascii=False)
    )
    response = requests.post(
        f"{settings.groq_api_base}/chat/completions",
        headers={"Authorization": f"Bearer {settings.groq_api_key}"},
        json={
            "model": settings.groq_model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "reasoning_format": "hidden",
            "reasoning_effort": "low",
            "messages": [
                {"role": "system", "content": "Return valid JSON only. Do not invent source facts."},
                {"role": "user", "content": prompt},
            ],
        },
        timeout=45,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    start, end = content.find("{"), content.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("Specialist LLM did not return a JSON object")
    parsed = json.loads(content[start : end + 1])
    model_conflicts = parsed.get("conflicts", [])
    if not isinstance(model_conflicts, list):
        model_conflicts = [str(model_conflicts)] if model_conflicts else []
    parsed["conflicts"] = list(dict.fromkeys([*model_conflicts, *fallback["conflicts"]]))
    parsed["evidence_sufficient"] = bool(parsed.get("evidence_sufficient", False)) and bool(
        fallback["evidence_sufficient"]
    )
    model_recommendations = parsed.get("recommendations", [])
    if not isinstance(model_recommendations, list):
        model_recommendations = [str(model_recommendations)] if model_recommendations else []
    parsed["recommendations"] = list(dict.fromkeys([*model_recommendations, *fallback["recommendations"]]))
    if parsed["conflicts"]:
        parsed["summary"] = "A source conflict was detected and must be escalated. " + str(parsed.get("summary", ""))
    parsed["specialist"] = "Subject Specialist"
    parsed["mode"] = "groq+local-rules"
    return parsed


@app.post("/a2a")
async def a2a_endpoint(request: Request) -> JSONResponse:
    packet = await request.json()
    request_id = packet.get("id")
    method = packet.get("method")
    if packet.get("jsonrpc") != "2.0" or method not in {"SendMessage", "message/send"}:
        return JSONResponse(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32601, "message": "Unsupported JSON-RPC method; expected SendMessage."},
            },
            status_code=200,
            headers={"A2A-Version": "1.0"},
        )

    params = packet.get("params", {})
    message = params.get("message", {})
    print(f"[A2A specialist] Received {method} id={request_id} contextId={message.get('contextId', 'not supplied')}")
    parts = message.get("parts", [])
    user_text = "\n".join(
        str(part.get("text", ""))
        for part in parts
        if "text" in part or part.get("kind") == "text" or part.get("type") == "text"
    )
    try:
        payload = json.loads(user_text)
        result = _llm_review(payload)
        print(
            f"[A2A specialist] Completed id={request_id}; "
            f"evidence_sufficient={result.get('evidence_sufficient')}; "
            f"conflicts={len(result.get('conflicts', []))}; mode={result.get('mode')}"
        )
        response_text = json.dumps(result, ensure_ascii=False)
        return JSONResponse(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "message": {
                        "messageId": str(uuid.uuid4()),
                        "contextId": message.get("contextId") or str(uuid.uuid4()),
                        "role": "ROLE_AGENT",
                        "parts": [{"text": response_text}],
                    }
                },
            },
            headers={"A2A-Version": "1.0"},
        )
    except Exception as exc:
        return JSONResponse(
            {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32000, "message": f"Specialist processing failed: {exc}"},
            },
            status_code=500,
            headers={"A2A-Version": "1.0"},
        )
