from __future__ import annotations

import sqlite3
from typing import Any, TypedDict

from app.config import settings
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.a2a_client import ask_remote_specialist
from app.crew_agents import run_crewai_agents
from app.rag import RAGService
from app.validation import contains_retrieved_citation, validate_quiz_citations


class StudyState(TypedDict, total=False):
    request_id: str
    topic: str
    num_questions: int
    difficulty: str
    evidence: list[dict[str, Any]]
    specialist_review: dict[str, Any]
    study_notes: str
    quiz_markdown: str
    review_feedback: str
    reviewer_decision: str
    revision_feedback: str
    revision_count: int
    review_flags: list[str]
    status: str
    approval_status: str
    approval_decision: dict[str, Any]
    teacher_name: str
    teacher_comments: str
    exception_reason: str
    final_output: str
    execution_mode: str


class StudyMateWorkflow:
    def __init__(self, rag: RAGService | None = None) -> None:
        self.rag = rag or RAGService()
        self._connection = sqlite3.connect(
            str(settings.checkpoint_db_path), check_same_thread=False, timeout=30
        )
        self._checkpointer = SqliteSaver(self._connection)
        self._checkpointer.setup()
        self.graph = self._build_graph()

    def _retrieve(self, state: StudyState) -> dict[str, Any]:
        evidence = self.rag.retrieve(state.get("topic", ""), top_k=settings.rag_top_k)
        return {"evidence": evidence, "revision_count": 0, "status": "processing"}

    def _specialist(self, state: StudyState) -> dict[str, Any]:
        try:
            review = ask_remote_specialist(state.get("topic", ""), state.get("evidence", []))
        except Exception as exc:
            # Remote specialist failure is recorded and escalated; it is never silently ignored.
            review = {
                "specialist": "Subject Specialist",
                "evidence_sufficient": False,
                "conflicts": [f"A2A specialist unavailable: {exc}"],
                "recommendations": ["Restart the A2A specialist service and retry."],
                "summary": "Remote specialist could not be reached.",
                "mode": "unavailable",
            }
        return {"specialist_review": review}

    def _run_agents(self, state: StudyState) -> dict[str, Any]:
        evidence = state.get("evidence", [])
        specialist_review = state.get("specialist_review", {})
        if not evidence:
            return {
                "study_notes": "No notes generated: the RAG index did not return relevant passages.",
                "quiz_markdown": "No quiz generated because the source documents did not provide sufficient evidence.",
                "review_feedback": "DECISION: ESCALATE\nNo relevant evidence was retrieved. Upload the relevant course material and request a new quiz.",
                "reviewer_decision": "ESCALATE",
                "review_flags": ["Missing evidence: no passages were retrieved from the supplied documents."],
                "execution_mode": "not_run",
            }

        agent_result = run_crewai_agents(
            {
                "topic": state.get("topic", ""),
                "num_questions": state.get("num_questions", 5),
                "difficulty": state.get("difficulty", "Intermediate"),
                "evidence": evidence,
                "specialist_review": specialist_review,
                "revision_feedback": state.get("revision_feedback", "No previous review."),
            }
        )
        review_text = agent_result.get("review_feedback", "DECISION: ESCALATE")
        first_line = review_text.strip().splitlines()[0].upper() if review_text.strip() else ""
        if "APPROVE" in first_line:
            decision = "APPROVE"
        elif "REVISE" in first_line:
            decision = "REVISE"
        else:
            decision = "ESCALATE"

        flags: list[str] = []
        conflicts = specialist_review.get("conflicts", [])
        if conflicts:
            flags.extend([f"A2A conflict: {item}" for item in conflicts])
        if not specialist_review.get("evidence_sufficient", True):
            flags.append("A2A specialist reported insufficient evidence.")
        if not agent_result.get("quiz_markdown") and decision == "APPROVE":
            decision = "ESCALATE"
            flags.append("Reviewer approved an empty quiz; escalation forced by validation.")
        if decision == "REVISE" and int(state.get("revision_count", 0)) >= 1:
            decision = "ESCALATE"
            flags.append("Unresolved reviewer issues remain after the allowed revision; teacher resolution is required.")
        # Require each question to contain an exact citation from retrieved evidence.
        quiz_text = agent_result.get("quiz_markdown", "")
        citation_issues = validate_quiz_citations(
            quiz_text, evidence, expected_questions=int(state.get("num_questions", 5))
        )
        if citation_issues:
            flags.extend(citation_issues)
            if int(state.get("revision_count", 0)) >= 1:
                decision = "ESCALATE"
            elif decision == "APPROVE":
                decision = "REVISE"

        notes_text = agent_result.get("study_notes", "")
        if notes_text and not contains_retrieved_citation(notes_text, evidence):
            flags.append("Study notes do not contain a retrieved source citation with a matching page or section.")
            if int(state.get("revision_count", 0)) >= 1:
                decision = "ESCALATE"
            elif decision == "APPROVE":
                decision = "REVISE"

        return {
            **agent_result,
            "reviewer_decision": decision,
            "review_flags": flags,
        }

    def _review_router(self, state: StudyState) -> str:
        decision = state.get("reviewer_decision", "ESCALATE")
        attempts = int(state.get("revision_count", 0))
        if decision == "REVISE" and attempts < 1:
            return "revise"
        return "human_review"

    def _revise(self, state: StudyState) -> dict[str, Any]:
        return {
            "revision_count": int(state.get("revision_count", 0)) + 1,
            "revision_feedback": state.get("review_feedback", "Please re-check support and citations."),
            "status": "revising",
        }

    def _human_review(self, state: StudyState) -> dict[str, Any]:
        conflicts = state.get("review_flags", [])
        specialist = state.get("specialist_review", {})
        human_decision = interrupt(
            {
                "request_id": state.get("request_id"),
                "topic": state.get("topic"),
                "quiz_markdown": state.get("quiz_markdown", ""),
                "study_notes": state.get("study_notes", ""),
                "review_feedback": state.get("review_feedback", ""),
                "review_flags": conflicts,
                "specialist_review": specialist,
                "evidence": state.get("evidence", []),
                "message": "Teacher approval is required before the quiz can be finalized or emailed.",
            }
        )
        approved = bool(human_decision.get("approved", False))
        edited = human_decision.get("edited_output")
        return {
            "approval_status": "approved" if approved else "rejected",
            "teacher_name": human_decision.get("teacher_name", "Teacher"),
            "teacher_comments": human_decision.get("comments", ""),
            "exception_reason": human_decision.get("exception_reason", ""),
            "final_output": edited if edited else state.get("quiz_markdown", ""),
            "status": "approved" if approved else "rejected",
            "approval_decision": human_decision,
        }

    def _approval_router(self, state: StudyState) -> str:
        return "approved" if state.get("approval_status") == "approved" else "rejected"

    @staticmethod
    def _approved(state: StudyState) -> dict[str, Any]:
        return {"status": "approved"}

    @staticmethod
    def _rejected(state: StudyState) -> dict[str, Any]:
        return {"status": "rejected"}

    def _build_graph(self):
        builder = StateGraph(StudyState)
        builder.add_node("retrieve_evidence", self._retrieve)
        builder.add_node("a2a_specialist", self._specialist)
        builder.add_node("crewai_agents", self._run_agents)
        builder.add_node("revise", self._revise)
        builder.add_node("human_review", self._human_review)
        builder.add_node("approved", self._approved)
        builder.add_node("rejected", self._rejected)

        builder.add_edge(START, "retrieve_evidence")
        builder.add_edge("retrieve_evidence", "a2a_specialist")
        builder.add_edge("a2a_specialist", "crewai_agents")
        builder.add_conditional_edges(
            "crewai_agents",
            self._review_router,
            {"revise": "revise", "human_review": "human_review"},
        )
        builder.add_edge("revise", "crewai_agents")
        builder.add_conditional_edges(
            "human_review",
            self._approval_router,
            {"approved": "approved", "rejected": "rejected"},
        )
        builder.add_edge("approved", END)
        builder.add_edge("rejected", END)
        return builder.compile(checkpointer=self._checkpointer)

    @staticmethod
    def thread_config(thread_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": thread_id}}

    def start(self, request_id: str, topic: str, num_questions: int, difficulty: str) -> dict[str, Any]:
        initial: StudyState = {
            "request_id": request_id,
            "topic": topic,
            "num_questions": num_questions,
            "difficulty": difficulty,
            "revision_count": 0,
            "status": "processing",
        }
        config = self.thread_config(request_id)
        self.graph.invoke(initial, config=config)
        snapshot = self.graph.get_state(config)
        return dict(snapshot.values)

    def resume(self, request_id: str, decision: dict[str, Any]) -> dict[str, Any]:
        config = self.thread_config(request_id)
        self.graph.invoke(Command(resume=decision), config=config)
        snapshot = self.graph.get_state(config)
        return dict(snapshot.values)
