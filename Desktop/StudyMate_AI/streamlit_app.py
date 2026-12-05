from __future__ import annotations

import os
from pathlib import Path

import requests
import streamlit as st
from dotenv import load_dotenv

from app.config import ROOT_DIR, settings

load_dotenv(ROOT_DIR / ".env")
API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
N8N_GENERATE_URL = os.getenv("N8N_GENERATE_WEBHOOK_URL", "").strip()

st.set_page_config(page_title="StudyMate AI", page_icon="📚", layout="wide")
st.title("📚 StudyMate AI")
st.caption("RAG-powered multi-agent study notes and quiz generator")

with st.sidebar:
    st.subheader("System status")
    try:
        health = requests.get(f"{API_BASE}/api/health", timeout=4).json()
        st.success("API connected")
        st.write(f"RAG chunks: {health.get('rag_chunks', 0)}")
        st.write(f"Demo mode: {health.get('demo_mode')}")
        st.write(f"n8n generation: {'configured' if health.get('n8n_generate_configured') else 'not configured'}")
        st.write(f"n8n approval: {'configured' if health.get('n8n_approval_configured') else 'not configured'}")
    except Exception:
        st.error("API unavailable. Start the FastAPI server on port 8000.")
    st.divider()
    st.markdown("**Workflow:** RAG → A2A Specialist → CrewAI Agents → LangGraph Review → Teacher Approval → n8n Email")


generate_tab, review_tab, history_tab = st.tabs(["Generate material", "Teacher approval", "Request history"])

with generate_tab:
    st.subheader("Create study notes and a quiz")
    uploaded = st.file_uploader(
        "Upload course material (PDF, Markdown or TXT)",
        type=["pdf", "md", "txt"],
        accept_multiple_files=True,
    )
    if uploaded and st.button("Upload and index documents", type="secondary"):
        files = [("files", (item.name, item.getvalue(), item.type or "application/octet-stream")) for item in uploaded]
        try:
            response = requests.post(f"{API_BASE}/api/documents", files=files, timeout=180)
            response.raise_for_status()
            st.success(f"Indexed {response.json()['index']['chunks']} chunks from uploaded files.")
        except Exception as exc:
            st.error(f"Upload/index failed: {exc}")

    with st.form("generate_form"):
        topic = st.text_input("Topic / chapter", placeholder="e.g. SQL Injection and Prepared Statements")
        col1, col2 = st.columns(2)
        with col1:
            num_questions = st.slider("Number of questions", 1, 20, 5)
        with col2:
            difficulty = st.selectbox("Difficulty", ["Easy", "Intermediate", "Hard"], index=1)
        submitted = st.form_submit_button("Generate for teacher review", type="primary")

    if submitted:
        if len(topic.strip()) < 3:
            st.warning("Enter a topic with at least three characters.")
        else:
            payload = {"topic": topic.strip(), "num_questions": num_questions, "difficulty": difficulty}
            with st.spinner("Retrieving passages and coordinating agents..."):
                try:
                    if N8N_GENERATE_URL:
                        response = requests.post(N8N_GENERATE_URL, json=payload, timeout=300)
                    else:
                        response = requests.post(f"{API_BASE}/api/generate", json=payload, timeout=300)
                    response.raise_for_status()
                    data = response.json()
                    state = data.get("state", {})
                    st.success(f"Request created: {data.get('request_id', 'see response')}")
                    st.info("The quiz is pending teacher approval. It is not emailed until a teacher approves it.")
                    st.markdown("#### Retrieved source passages")
                    for item in state.get("evidence", []):
                        with st.expander(item.get("citation", "Source passage")):
                            st.write(item.get("text", ""))
                    st.markdown("#### Draft quiz")
                    st.markdown(state.get("quiz_markdown", "No quiz was generated."))
                    st.markdown("#### Reviewer and specialist findings")
                    st.write(state.get("review_feedback", ""))
                    st.json(state.get("specialist_review", {}))
                    if state.get("review_flags"):
                        st.warning("Escalation flags: " + " | ".join(state["review_flags"]))
                    st.caption("Open the Teacher approval tab to approve, edit, or reject this request.")
                except Exception as exc:
                    detail = getattr(getattr(exc, "response", None), "text", "")
                    st.error(f"Generation failed: {exc}\n{detail}")

with review_tab:
    st.subheader("Teacher review queue")
    try:
        pending_response = requests.get(f"{API_BASE}/api/requests", params={"status": "pending_approval"}, timeout=10)
        pending_response.raise_for_status()
        pending = pending_response.json().get("requests", [])
    except Exception as exc:
        pending = []
        st.error(f"Could not load requests: {exc}")

    if not pending:
        st.info("No requests are waiting for approval.")
    else:
        labels = {
            f"{item['topic']} · {item['id'][:8]} · {item['created_at']}": item["id"]
            for item in pending
        }
        selected_label = st.selectbox("Select a request", list(labels))
        request_id = labels[selected_label]
        try:
            record = requests.get(f"{API_BASE}/api/requests/{request_id}", timeout=10).json()
            state = record["state"]
            st.markdown(f"**Topic:** {record['topic']}")
            if state.get("review_flags"):
                st.warning("Escalation flags:\n\n" + "\n".join(f"- {x}" for x in state["review_flags"]))
            st.markdown("#### Draft quiz (editable)")
            edited_output = st.text_area(
                "Teacher-edited final output",
                value=state.get("quiz_markdown", ""),
                height=420,
                key=f"quiz_{request_id}",
            )
            with st.expander("Study notes"):
                st.markdown(state.get("study_notes", ""))
            with st.expander("RAG source passages"):
                for passage in state.get("evidence", []):
                    st.markdown(f"**{passage.get('citation')}**")
                    st.write(passage.get("text", ""))
            with st.expander("A2A specialist exchange"):
                st.json(state.get("specialist_review", {}))
            with st.expander("CrewAI reviewer feedback"):
                st.write(state.get("review_feedback", ""))

            teacher_name = st.text_input("Teacher name", value="Faculty Reviewer", key=f"teacher_{request_id}")
            comments = st.text_area("Teacher comments", key=f"comments_{request_id}")
            has_flags = bool(state.get("review_flags")) or bool(state.get("specialist_review", {}).get("conflicts"))
            exception_reason = ""
            if has_flags:
                exception_reason = st.text_area(
                    "Exception reason (required to approve a flagged request)",
                    key=f"exception_{request_id}",
                )
            approve_col, reject_col = st.columns(2)
            with approve_col:
                approve_clicked = st.button("Approve and trigger n8n email", type="primary", key=f"approve_{request_id}")
            with reject_col:
                reject_clicked = st.button("Reject", key=f"reject_{request_id}")

            if approve_clicked or reject_clicked:
                decision = {
                    "approved": approve_clicked,
                    "teacher_name": teacher_name,
                    "comments": comments,
                    "exception_reason": exception_reason,
                    "edited_output": edited_output,
                }
                try:
                    response = requests.post(
                        f"{API_BASE}/api/requests/{request_id}/decision",
                        json=decision,
                        timeout=30,
                    )
                    response.raise_for_status()
                    result = response.json()
                    if approve_clicked:
                        st.success(f"Approved. n8n triggered: {result.get('n8n_triggered')}")
                        if result.get("n8n_error"):
                            st.warning(result["n8n_error"])
                    else:
                        st.info("Request rejected. No email will be sent.")
                    st.rerun()
                except Exception as exc:
                    detail = getattr(getattr(exc, "response", None), "text", "")
                    st.error(f"Decision failed: {exc}\n{detail}")
        except Exception as exc:
            st.error(f"Could not display selected request: {exc}")

with history_tab:
    st.subheader("Recent requests")
    try:
        history = requests.get(f"{API_BASE}/api/requests", params={"limit": 50}, timeout=10).json().get("requests", [])
        if history:
            st.dataframe(
                [
                    {
                        "Request ID": item["id"],
                        "Topic": item["topic"],
                        "Status": item["status"],
                        "Email": item["email_status"],
                        "Created": item["created_at"],
                    }
                    for item in history
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No requests yet.")
    except Exception as exc:
        st.error(f"Could not load history: {exc}")
