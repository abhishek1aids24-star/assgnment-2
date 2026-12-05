StudyMate AI - Citation Validation Fix v2

ROOT CAUSE
The RAG index stores citations such as `Module3.pdf, page 13`, but the LLM
outputs `Module 3.pdf, page 13`. The previous fix normalized Unicode spaces
but did not normalize the filename spacing.

REPLACE ONE FILE in the existing StudyMate_AI project:
  app/validation.py

The other application files from the previous patch remain unchanged.

Run from the StudyMate_AI project root with .venv activated:
  python -m compileall app
  pytest -q tests

Restart FastAPI and create a NEW request. Old saved requests are not
revalidated automatically. The check still requires the same document name
(after whitespace normalization) and the same page/section identifier.
