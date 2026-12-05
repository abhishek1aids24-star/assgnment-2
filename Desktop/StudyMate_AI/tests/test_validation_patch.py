from app.validation import contains_retrieved_citation, validate_quiz_citations


def test_normalizes_narrow_no_break_spaces_in_quiz_citations():
    evidence = [{"citation": "Module 3.pdf, page 13"}]
    quiz = (
        "### Q1. What does the vector database do?\n"
        "Answer: B\n"
        "Citation: [Module\u202f3.pdf, page\u202f13]"
    )
    assert validate_quiz_citations(quiz, evidence, expected_questions=1) == []


def test_accepts_plain_text_q_headings():
    evidence = [{"citation": "Module 3.pdf, page 16"}]
    quiz = "Q1. Which pooling method?\nAnswer: B\nCitation: Module 3.pdf, page 16"
    assert validate_quiz_citations(quiz, evidence, expected_questions=1) == []


def test_rejects_wrong_page_even_if_filename_matches():
    evidence = [{"citation": "Module 3.pdf, page 13"}]
    quiz = "### Q1. What does it say?\nCitation: Module 3.pdf, page 16"
    issues = validate_quiz_citations(quiz, evidence, expected_questions=1)
    assert len(issues) == 1


def test_notes_check_accepts_unicode_spacing():
    evidence = [{"citation": "Module 3.pdf, page 9"}]
    assert contains_retrieved_citation("Source: Module\u202f3.pdf, page\u202f9", evidence)
