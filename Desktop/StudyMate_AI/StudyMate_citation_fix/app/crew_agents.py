from __future__ import annotations

import re
from typing import Any

from app.config import settings


def _format_evidence(evidence: list[dict[str, Any]]) -> str:
    if not evidence:
        return "NO RETRIEVED EVIDENCE. Do not invent course content."
    lines = []
    for index, item in enumerate(evidence, start=1):
        lines.append(
            f"[E{index}] Citation: {item['citation']}\nPassage: {item['text']}"
        )
    return "\n\n".join(lines)


def _demo_result(inputs: dict[str, Any]) -> dict[str, str]:
    evidence = inputs.get("evidence", [])
    specialist = inputs.get("specialist_review", {})
    if specialist.get("conflicts"):
        evidence = [
            item for item in evidence
            if not any(marker in str(item.get("source", "")).lower() for marker in ("draft", "unreviewed", "conflict"))
        ]
    topic = inputs.get("topic", "the supplied study material")
    count = int(inputs.get("num_questions", 5))
    passages = _format_evidence(evidence)
    citations = "; ".join(sorted({item["citation"] for item in evidence})) or "No source evidence"
    if not evidence:
        return {
            "study_notes": "No notes generated because no relevant passages were retrieved. Upload relevant course material and try again.",
            "quiz_markdown": "No quiz generated. The system escalated this request because the supplied documents did not contain relevant evidence.",
            "review_feedback": "DECISION: ESCALATE\nReason: No retrievable source passages were found.",
        }

    notes = (
        f"# Study Notes: {topic}\n\n"
        "These notes are grounded in the retrieved passages below. Check the citations against the source files.\n\n"
        f"{passages}\n\n**Sources:** {citations}"
    )
    # The demo output intentionally uses an evidence-check question format rather than inventing facts.
    questions = []
    for index in range(1, count + 1):
        item = evidence[(index - 1) % len(evidence)]
        snippet = re.sub(r"\s+", " ", item["text"]).strip()
        snippet = snippet[:240].rstrip()
        questions.append(
            f"### Q{index}. Which statement is supported by the supplied passage?\n"
            f"A. {snippet}\n"
            "B. The passage states the opposite of this information.\n"
            "C. The passage contains no information about the topic.\n"
            "D. None of the above.\n\n"
            f"**Correct answer:** A\n\n"
            f"**Explanation:** Option A is taken directly from the retrieved passage.\n\n"
            f"**Citation:** {item['citation']}"
        )
    quiz = f"# Practice Quiz: {topic}\n\n" + "\n\n".join(questions)
    return {
        "study_notes": notes,
        "quiz_markdown": quiz,
        "review_feedback": "DECISION: APPROVE\nDemo-mode reviewer checked that every generated item includes a retrieved source citation. Replace demo mode with the configured LLM before collecting submission evidence.",
    }


def run_crewai_agents(inputs: dict[str, Any]) -> dict[str, str]:
    """Run the three required CrewAI agents in a sequential collaboration."""
    if settings.demo_mode:
        result = _demo_result(inputs)
        result["execution_mode"] = "demo"
        return result
    if not settings.groq_api_key:
        raise RuntimeError(
            "GROQ_API_KEY is missing. Add it to .env, or set DEMO_MODE=true only for a local smoke test."
        )

    try:
        from crewai import Agent, Crew, LLM, Process, Task
    except ImportError as exc:
        raise RuntimeError("CrewAI is not installed. Install requirements.txt first.") from exc

    llm = LLM(
        model=f"groq/{settings.groq_model}",
        api_key=settings.groq_api_key,
        temperature=0.2,
    )
    analyst = Agent(
        role="Content Analyst",
        goal="Extract accurate, structured study notes from retrieved course passages.",
        backstory=(
            "You are a careful academic content analyst. You only use supplied passages, "
            "preserve technical meaning, and attach source/page/section citations to facts."
        ),
        llm=llm,
        verbose=False,
        allow_delegation=False,
        max_iter=3,
    )
    creator = Agent(
        role="Quiz Creator",
        goal="Create a useful multiple-choice quiz supported entirely by the notes and retrieved passages.",
        backstory=(
            "You are an experienced university assessment designer. Every question has four options, "
            "one correct answer, a short explanation, and at least one exact source citation."
        ),
        llm=llm,
        verbose=False,
        allow_delegation=False,
        max_iter=3,
    )
    reviewer = Agent(
        role="Accuracy Reviewer",
        goal="Find unsupported questions, wrong answers, duplicate questions, and citation errors.",
        backstory=(
            "You are a strict academic examiner. You reject unsupported claims, never repair a factual gap "
            "using outside knowledge, and escalate contradictions or missing evidence."
        ),
        llm=llm,
        verbose=False,
        allow_delegation=False,
        max_iter=3,
    )

    evidence_text = _format_evidence(inputs.get("evidence", []))
    specialist = inputs.get("specialist_review", {})
    revision_feedback = inputs.get("revision_feedback", "No previous review.")
    content_task = Task(
        description=(
            "Prepare concise, well-structured study notes for topic: {topic}.\n"
            "Difficulty: {difficulty}.\nRetrieved evidence:\n" + evidence_text +
            "\nRemote A2A specialist assessment:\n" + str(specialist) +
            "\nPrior reviewer feedback (if revising):\n" + str(revision_feedback) +
            "\nRules: do not use outside facts; mark any conflict or missing evidence; "
            "cite each factual subsection as [Source: filename, page N] or [Source: filename, section: heading]."
        ),
        expected_output="Markdown study notes with factual statements and source/page or source/section citations.",
        agent=analyst,
    )
    quiz_task = Task(
        description=(
            "Create exactly {num_questions} multiple-choice questions for topic: {topic}. "
            "Difficulty: {difficulty}.\nUse the analyst's notes and the retrieved evidence only.\n"
            "Prior reviewer feedback that MUST be applied to this revision:\n" + str(revision_feedback) + "\n"
            "Format every question heading exactly as '### Q1.', '### Q2.' and so on. "
            "For each question provide A-D options, exactly one answer, a brief explanation, and one exact citation copied from the retrieved evidence block. "
            "Copy citation characters exactly, including ordinary spaces; do not insert non-breaking or narrow spaces. "
            "If prior feedback identifies an unsupported question and supplies a correction, replace that question in the quiz itself; do not merely repeat the recommendation in the audit. "
            "Do not ask about facts that are absent from the evidence. Avoid questions whose answers depend on the conflicting passages. "
            "If insufficient evidence exists, state that no valid question can be written rather than guessing."
        ),
        expected_output="A clean Markdown quiz with the correct answer, explanation and exact citation for every item.",
        agent=creator,
        context=[content_task],
    )
    review_task = Task(
        description=(
            "Review the final notes and final quiz against the original retrieved passages and A2A specialist assessment.\n"
            "Check every answer, every source citation, evidence coverage, ambiguity, duplication and conflicts.\n"
            "Do not provide a proposed replacement item as a substitute for checking the actual quiz. If the quiz needs revision, return REVISE and identify the exact question; the next workflow pass must apply that change.\n"
            "Your FIRST line must be exactly one of:\nDECISION: APPROVE\nDECISION: REVISE\nDECISION: ESCALATE\n"
            "Use REVISE only for fixable unsupported/unclear quiz items and list exact corrections. Use ESCALATE for missing evidence or unresolved source conflicts. "
            "APPROVE only when all questions are traceable to evidence and citations match.\n"
            "Original evidence:\n" + evidence_text + "\nA2A specialist assessment:\n" + str(specialist)
        ),
        expected_output="A first-line decision followed by a concise audit of each issue and the citations checked.",
        agent=reviewer,
        context=[content_task, quiz_task],
    )
    crew = Crew(
        agents=[analyst, creator, reviewer],
        tasks=[content_task, quiz_task, review_task],
        process=Process.sequential,
        verbose=False,
    )
    result = crew.kickoff(
        inputs={
            "topic": inputs.get("topic", "General study topic"),
            "difficulty": inputs.get("difficulty", "Intermediate"),
            "num_questions": int(inputs.get("num_questions", 5)),
        }
    )
    task_outputs = getattr(result, "tasks_output", None) or []
    if not task_outputs:
        task_outputs = getattr(result, "tasks", []) or []
    outputs = [getattr(getattr(item, "output", item), "raw", str(getattr(item, "output", item))) for item in task_outputs]
    if len(outputs) >= 3:
        notes, quiz, review = outputs[0], outputs[1], outputs[2]
    else:
        combined = getattr(result, "raw", str(result))
        notes = "# Study Notes\n\n" + combined
        quiz = combined
        review = "DECISION: ESCALATE\nCrewAI did not return all three task outputs; human review is required."
    return {
        "study_notes": str(notes),
        "quiz_markdown": str(quiz),
        "review_feedback": str(review),
        "execution_mode": "crewai",
    }
