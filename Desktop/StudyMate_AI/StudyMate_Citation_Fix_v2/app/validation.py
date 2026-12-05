from __future__ import annotations

import re
import unicodedata
from typing import Any

# Accept Markdown headings (### Q1.) and plain-text headings (Q1.).
_QUESTION_HEADING = re.compile(
    r"(?im)^\s*(?:#{1,6}\s*)?(?:Q|Question)\s*(\d+)\s*[.:)]"
)


def normalize_citation_text(value: Any) -> str:
    """Normalize Unicode and whitespace for citation comparisons."""
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = "".join(" " if char.isspace() else char for char in text)
    # Remove zero-width formatting characters sometimes inserted by rich text.
    text = "".join(
        char for char in text if unicodedata.category(char) != "Cf"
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


def _compact_citation(value: str) -> str:
    """Remove all whitespace after Unicode normalization.

    The document index may store `Module3.pdf, page 13` while an LLM writes
    `Module 3.pdf, page 13` (or uses narrow no-break spaces). Compacting the
    whole citation makes those equivalent without dropping the page number.
    """
    return re.sub(r"\s+", "", normalize_citation_text(value))


def _citation_occurs(text: str, citation: str) -> bool:
    compact_text = _compact_citation(text)
    compact_value = _compact_citation(citation)
    if not compact_value:
        return False

    # Do not accept page 13 as a match inside page 130.
    pattern = re.compile(
        rf"(?<![a-z0-9]){re.escape(compact_value)}(?!\d)",
        flags=re.IGNORECASE,
    )
    return pattern.search(compact_text) is not None


def contains_retrieved_citation(text: str, evidence: list[dict[str, Any]]) -> bool:
    """Return True only if text includes a retrieved source/page citation.

    Whitespace is ignored for matching because source filenames sometimes
    lose spaces during PDF metadata/index serialization. The source name and
    page/section remain part of the match; a different page is not accepted.
    """
    if not normalize_citation_text(text):
        return False

    for item in evidence:
        citation = _citation_for_evidence(item)
        if citation and _citation_occurs(text, citation):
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
