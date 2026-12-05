from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from api import a2a_server
from app.config import settings
from app.validation import validate_quiz_citations


def test_a2a_agent_card_declares_jsonrpc_10() -> None:
    card = TestClient(a2a_server.app).get("/.well-known/agent-card.json").json()
    assert card["version"] == "1.0.0"
    assert card["supportedInterfaces"][0]["protocolBinding"] == "JSONRPC"
    assert card["supportedInterfaces"][0]["protocolVersion"] == "1.0"


def test_a2a_send_message_returns_direct_agent_message(monkeypatch) -> None:
    monkeypatch.setattr(settings, "groq_api_key", "")
    packet = {
        "jsonrpc": "2.0",
        "id": "test-request-1",
        "method": "SendMessage",
        "params": {
            "message": {
                "messageId": "test-message-1",
                "contextId": "test-request-1",
                "role": "ROLE_USER",
                "parts": [
                    {
                        "text": json.dumps(
                            {
                                "topic": "primary key NULL",
                                "evidence": [
                                    {
                                        "source": "DBMS_Module_3.md",
                                        "text": "A primary key cannot contain NULL values.",
                                    },
                                    {
                                        "source": "DBMS_Draft_Conflicting_Notes.md",
                                        "text": "Draft says a primary key may contain NULL values. Deliberate conflict test.",
                                    },
                                ],
                            }
                        )
                    }
                ],
            }
        },
    }
    response = TestClient(a2a_server.app).post("/a2a", json=packet)
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == "test-request-1"
    assert data["result"]["message"]["role"] == "ROLE_AGENT"
    assert data["result"]["message"]["contextId"] == "test-request-1"
    body = json.loads(data["result"]["message"]["parts"][0]["text"])
    assert body["conflicts"]
    assert body["evidence_sufficient"] is True


def test_a2a_rejects_unknown_method() -> None:
    response = TestClient(a2a_server.app).post(
        "/a2a", json={"jsonrpc": "2.0", "id": "x", "method": "Unknown", "params": {}}
    )
    assert response.status_code == 200
    assert response.json()["error"]["code"] == -32601


def test_n8n_export_is_valid_and_has_human_gated_delivery() -> None:
    path = Path(__file__).resolve().parents[1] / "n8n" / "studymate_workflow.json"
    workflow = json.loads(path.read_text(encoding="utf-8"))
    nodes = {node["name"]: node for node in workflow["nodes"]}
    assert "Is Human Approved?" in nodes
    assert "Gmail Send Approved Quiz" in nodes
    assert "Search Recipient Test Inbox" in nodes
    assert "Mark Receipt Verified" in nodes
    assert nodes["Was Email Received?"]["type"].endswith(".if")
    assert "Record Receipt Not Verified" in nodes

    for source, branches in workflow["connections"].items():
        assert source in nodes
        for outputs in branches.values():
            for branch in outputs:
                for target in branch:
                    assert target["node"] in nodes


def test_bundled_conflict_document_is_flagged_by_specialist() -> None:
    sample_dir = Path(__file__).resolve().parents[1] / "sample_documents"
    payload = {
        "topic": "primary key NULL constraint",
        "evidence": [
            {"source": path.name, "text": path.read_text(encoding="utf-8")}
            for path in [sample_dir / "DBMS_Module_3.md", sample_dir / "DBMS_Draft_Conflicting_Notes.md"]
        ],
    }
    result = a2a_server._fallback_review(payload)
    assert result["evidence_sufficient"] is True
    assert result["conflicts"]
    assert "primary key" in result["conflicts"][0].lower()


def test_specialist_escalates_when_no_evidence_is_retrieved() -> None:
    result = a2a_server._fallback_review({"topic": "unknown topic", "evidence": []})
    assert result["evidence_sufficient"] is False
    assert result["conflicts"] == []


def test_api_does_not_overwrite_final_n8n_receipt_status() -> None:
    api_source = (Path(__file__).resolve().parents[1] / "api" / "main.py").read_text(encoding="utf-8")
    assert 'update_email_status(request_id, "queued_for_n8n")' not in api_source
    assert 'n8n_approval_workflow_completed' in api_source


def test_every_quiz_question_must_have_a_retrieved_page_or_section_citation() -> None:
    evidence = [{"citation": "DBMS_Module_4.md, section: SQL Injection Basics"}]
    quiz = (
        "### Q1. What is SQL injection?\n\n"
        "A. ...\n\nCorrect answer: A\nCitation: DBMS_Module_4.md, section: SQL Injection Basics\n\n"
        "### Q2. How do parameterized queries help?\n\n"
        "A. ...\n\nCorrect answer: A\nCitation: DBMS_Module_4.md, section: SQL Injection Basics"
    )
    assert validate_quiz_citations(quiz, evidence, expected_questions=2) == []


def test_missing_question_citation_is_reported() -> None:
    evidence = [{"citation": "DBMS_Module_4.md, page 2"}]
    quiz = "### Q1. What does the note say?\n\nA. ...\n\nCorrect answer: A"
    issues = validate_quiz_citations(quiz, evidence, expected_questions=1)
    assert len(issues) == 1
    assert "Question 1" in issues[0]
