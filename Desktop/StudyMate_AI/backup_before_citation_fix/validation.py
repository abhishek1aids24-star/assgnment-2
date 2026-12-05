from __future__ import annotations
import unicodedata
import re
from typing import Any


_QUESTION_HEADING = re.compile(r"(?im)^\s*#{1,6}\s*(?:Q|Question)\s*(\d+)\s*[.:)]")


def validate_quiz_citations(
    quiz_markdown: str,
    evidence: list[dict[str, Any]],
    expected_questions: int | None = None,
) -> list[str]:
    """Require a source/page-or-section citation inside every numbered quiz item."""
    if not quiz_markdown.strip():
        return ["Quiz output is empty."]

    headings = list(_QUESTION_HEADING.finditer(quiz_markdown))
    if not headings:
        return ["Could not identify numbered question headings in the form '### Q1.'; per-question citations cannot be validated."]

    issues: list[str] = []
    if expected_questions is not None and len(headings) != expected_questions:
        issues.append(
            f"Expected {expected_questions} numbered questions but found {len(headings)}."
        )

    allowed_citations = [
        str(item.get("citation", "")).strip()
        for item in evidence
        if str(item.get("citation", "")).strip()
    ]

    for index, heading in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(quiz_markdown)
        question_number = heading.group(1)
        block = quiz_markdown[heading.start() : end]
        if not contains_retrieved_citation(block, evidence):
            issues.append(
                f"Question {question_number} is missing an exact retrieved source citation with its page or section."
            )
    return issues
def normalize_citation_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", str(text or ""))

    text = "".join(
        " " if unicodedata.category(char) == "Zs" else char
        for char in text
    )

    return re.sub(r"\s+", " ", text).casefold().strip()


def contains_retrieved_citation(text, evidence):
    normalized_text = normalize_citation_text(text)

    return any(
        normalize_citation_text(item.get("citation", ""))
        in normalized_text
        for item in evidence
        if item.get("citation")
    )