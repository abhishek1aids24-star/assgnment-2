from __future__ import annotations

import json
import uuid
import requests

from app.config import settings


def ask_remote_specialist(topic: str, evidence: list[dict], timeout: int = 60) -> dict:
    """Call the separate specialist process using A2A 1.0 JSON-RPC SendMessage."""
    payload_text = json.dumps(
        {"topic": topic, "evidence": evidence}, ensure_ascii=False
    )
    request_id = str(uuid.uuid4())
    body = {
        "jsonrpc": "2.0",
        "id": request_id,
        "method": "SendMessage",
        "params": {
            "message": {
                "messageId": str(uuid.uuid4()),
                "contextId": request_id,
                "role": "ROLE_USER",
                "parts": [{"text": payload_text}],
            }
        },
    }
    response = requests.post(settings.a2a_agent_url, json=body, timeout=timeout)
    response.raise_for_status()
    packet = response.json()
    if packet.get("error"):
        raise RuntimeError(f"A2A specialist error: {packet['error']}")
    result = packet.get("result", {})
    # A2A 1.0 SendMessageResponse wraps an immediate reply in result.message.
    # The direct form is accepted only for older compatible servers.
    message_result = result.get("message", result)
    parts = message_result.get("parts", [])
    text_parts = [part.get("text", "") for part in parts if "text" in part]
    if not text_parts:
        # Also accept legacy A2A JSON encodings.
        text_parts = [part.get("text", "") for part in parts if part.get("kind") == "text" or part.get("type") == "text"]
    if not text_parts:
        raise RuntimeError("A2A response contained no text part")
    print(f"[A2A client] Received specialist response for contextId={request_id}")
    raw = "\n".join(text_parts)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"summary": raw, "conflicts": [], "evidence_sufficient": bool(evidence)}
