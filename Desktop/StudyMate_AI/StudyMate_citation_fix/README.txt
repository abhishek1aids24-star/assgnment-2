StudyMate AI - Citation validation fix

Replace these three files in your local project:
  app/validation.py
  app/workflow.py
  app/crew_agents.py

Keep a backup of your existing files first.

Then, from the StudyMate_AI project root with .venv activated, run:
  python -m compileall app
  pytest -q tests

Restart the FastAPI process after replacing the files. Create a NEW request;
old saved requests are not reprocessed automatically.

The validation accepts Unicode-equivalent spaces (including U+202F narrow
no-break spaces) but still requires the same source filename and page/section.
The quiz prompt also explicitly tells the Quiz Creator to apply reviewer
corrections to the quiz itself, rather than only repeating them in the audit.
