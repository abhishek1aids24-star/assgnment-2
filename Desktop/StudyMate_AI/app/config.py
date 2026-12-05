from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")
os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    root_dir = ROOT_DIR
    data_dir = ROOT_DIR / "data"
    documents_dir = data_dir / "documents"
    chroma_dir = data_dir / "chroma"
    db_dir = data_dir / "db"
    app_db_path = db_dir / "studymate.sqlite3"
    checkpoint_db_path = db_dir / "langgraph_checkpoints.sqlite3"

    groq_api_key = os.getenv("GROQ_API_KEY", "").strip()
    groq_model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()
    groq_api_base = os.getenv("GROQ_API_BASE", "https://api.groq.com/openai/v1").rstrip("/")
    demo_mode = _bool("DEMO_MODE", False)

    embedding_model = os.getenv(
        "EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
    )
    rag_top_k = int(os.getenv("RAG_TOP_K", "6"))
    rag_max_distance = float(os.getenv("RAG_MAX_DISTANCE", "0.82"))

    a2a_agent_url = os.getenv("A2A_AGENT_URL", "http://127.0.0.1:9001/a2a").strip()
    api_base_url = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    n8n_generate_webhook_url = os.getenv("N8N_GENERATE_WEBHOOK_URL", "").strip()
    n8n_approval_webhook_url = os.getenv("N8N_APPROVAL_WEBHOOK_URL", "").strip()

    test_inbox_email = os.getenv("TEST_INBOX_EMAIL", "").strip()

    for path in (data_dir, documents_dir, chroma_dir, db_dir):
        path.mkdir(parents=True, exist_ok=True)


settings = Settings()
