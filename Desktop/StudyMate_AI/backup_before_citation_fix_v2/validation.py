from __future__ import annotations

import re
import unicodedata
from typing import Any

# Accept Markdown headings (### Q1.) and plain-text headings (Q1.).
_QUESTION_HEADING = re.compile(
    r"(?im)^\s*(?:#{1,6}\s*)?(?:Q|Question)\s*(\d+)\s*[.:)]"
)


def normalize_citation_text(value: Any) -> str:
    """Normalize Unicode spacing/punctuation so citations are compared reliably.

    LLMs sometimes emit narrow no-break spaces (U+202F), non-breaking spaces
    (U+00A0), or full-width characters. NFKC plus whitespace normalization
    makes those equivalent to the citation stored by the RAG retriever.
    """
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = "".join(" " if char.isspace() else char for char in text)
    # Remove zero-width formatting characters sometimes inserted by rich text.
    text = "".join(
        char for char in text
        if unicodedata.category(char) != "Cf"
    )
    return re.sub(r"\s+", " ", text).casefold().strip()


def _citation_for_evidence(item: dict[str, Any]) -> str:
    citation = str(item.get("citation", "") or "").strip()
    if citation:
        return citation

    # Fallback for evidence created by older persisted indexes/state objects.
    source = str(item.get("source", "") or "").strip()
    page = item.get("page")
    section = str(item.get("section", "") or "").strip()
    if not source:
        return ""
    if page is not None and str(page).strip():
        return f"{source}, page {page}"
    if section:
        return f"{source}, section: {section}"
    return ""


def contains_retrieved_citation(text: str, evidence: list[dict[str, Any]]) -> bool:
    """Return True only when text contains a source/page-or-section citation
    represented by the retrieved evidence metadata.
    """
    normalized_text = normalize_citation_text(text)
    if not normalized_text:
        return False

    for item in evidence:
        citation = _citation_for_evidence(item)
        normalized_citation = normalize_citation_text(citation)
        if normalized_citation and normalized_citation in normalized_text:
            return True
    return False


def validate_quiz_citations(
    quiz_markdown: str,
    evidence: list[dict[str, Any]],
    expected_questions: int | None = None,
) -> list[str]:
    """Require each numbered quiz item to contain a retrieved source citation."""
    if not quiz_markdown.strip():
        return ["Quiz output is empty."]

    headings = list(_QUESTION_HEADING.finditer(quiz_markdown))
    if not headings:
        return [
            "Could not identify numbered question headings (for example, '### Q1.'); "
            "per-question citations cannot be validated."
        ]

    issues: list[str] = []
    if expected_questions is not None and len(headings) != expected_questions:
        issues.append(
            f"Expected {expected_questions} numbered questions but found {len(headings)}."
        )

    for index, heading in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(quiz_markdown)
        question_number = heading.group(1)
        block = quiz_markdown[heading.start():end]
        if not contains_retrieved_citation(block, evidence):
            issues.append(
                f"Question {question_number} is missing a retrieved source citation "
                "with a matching page or section."
            )
    return issues
