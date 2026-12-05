from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

import chromadb
from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
from pypdf import PdfReader

from app.config import settings


class RAGService:
    """Page/section-aware RAG backed by persistent ChromaDB vectors."""

    def __init__(self) -> None:
        self._client = chromadb.PersistentClient(path=str(settings.chroma_dir))
        self._embedding_function = SentenceTransformerEmbeddingFunction(
            model_name=settings.embedding_model
        )
        self._collection = self._client.get_or_create_collection(
            name="studymate_materials",
            embedding_function=self._embedding_function,
            metadata={"hnsw:space": "cosine"},
        )

    @staticmethod
    def split_text(text: str, max_chars: int = 1100, overlap: int = 160) -> list[str]:
        """Split text into overlapping chunks without dropping text."""
        normalized = re.sub(r"\s+", " ", text).strip()
        if not normalized:
            return []
        chunks: list[str] = []
        start = 0
        while start < len(normalized):
            end = min(len(normalized), start + max_chars)
            if end < len(normalized):
                boundary = normalized.rfind(". ", start + max_chars // 2, end)
                if boundary > start:
                    end = boundary + 1
            chunk = normalized[start:end].strip()
            if chunk:
                chunks.append(chunk)
            if end >= len(normalized):
                break
            start = max(start + 1, end - overlap)
        return chunks

    @staticmethod
    def _markdown_sections(path: Path) -> list[tuple[str, str]]:
        text = path.read_text(encoding="utf-8", errors="replace")
        sections: list[tuple[str, list[str]]] = []
        current = "Introduction"
        buffer: list[str] = []
        for line in text.splitlines():
            heading = re.match(r"^#{1,6}\s+(.+)$", line.strip())
            if heading:
                if buffer:
                    sections.append((current, buffer))
                current = heading.group(1).strip()
                buffer = []
            else:
                buffer.append(line)
        if buffer:
            sections.append((current, buffer))
        if not sections:
            sections = [("Document", text.splitlines())]
        return [(section, "\n".join(lines).strip()) for section, lines in sections]

    def _read_file(self, path: Path) -> list[tuple[str, str, int | None]]:
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            reader = PdfReader(str(path))
            return [
                (f"Page {index + 1}", page.extract_text() or "", index + 1)
                for index, page in enumerate(reader.pages)
            ]
        if suffix in {".md", ".txt"}:
            return [(section, content, None) for section, content in self._markdown_sections(path)]
        return []

    def reindex_directory(self, directory: Path | None = None) -> dict[str, int]:
        # Bundle sample material with the repository and keep user uploads in data/documents.
        # Reindexing the default collection includes both locations so a fresh checkout works.
        directories = [directory] if directory is not None else [
            settings.root_dir / "sample_documents",
            settings.documents_dir,
        ]
        try:
            self._client.delete_collection("studymate_materials")
        except Exception:
            pass
        self._collection = self._client.get_or_create_collection(
            name="studymate_materials",
            embedding_function=self._embedding_function,
            metadata={"hnsw:space": "cosine"},
        )

        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict[str, Any]] = []
        file_count = 0
        candidates = {
            path.resolve()
            for source_dir in directories
            if source_dir is not None and source_dir.exists()
            for path in source_dir.rglob("*")
            if path.is_file() and path.suffix.lower() in {".pdf", ".md", ".txt"}
        }
        for path in sorted(candidates):
            file_count += 1
            try:
                sections = self._read_file(path)
            except Exception as exc:
                print(f"[RAG] Skipping {path.name}: {exc}")
                continue
            for section, content, page in sections:
                for chunk_no, chunk in enumerate(self.split_text(content)):
                    stable = f"{path.name}|{section}|{page}|{chunk_no}|{chunk}"
                    chunk_id = hashlib.sha1(stable.encode("utf-8")).hexdigest()
                    ids.append(chunk_id)
                    documents.append(chunk)
                    metadata: dict[str, Any] = {
                        "source": path.name,
                        "section": section,
                        "chunk": chunk_no,
                    }
                    if page is not None:
                        metadata["page"] = page
                    metadatas.append(metadata)

        if ids:
            batch_size = 64
            for start in range(0, len(ids), batch_size):
                self._collection.add(
                    ids=ids[start : start + batch_size],
                    documents=documents[start : start + batch_size],
                    metadatas=metadatas[start : start + batch_size],
                )
        return {"files": file_count, "chunks": len(ids)}

    def retrieve(self, query: str, top_k: int | None = None) -> list[dict[str, Any]]:
        if self._collection.count() == 0:
            self.reindex_directory()
        if self._collection.count() == 0:
            return []
        result = self._collection.query(
            query_texts=[query],
            n_results=min(top_k or settings.rag_top_k, self._collection.count()),
            include=["documents", "metadatas", "distances"],
        )
        docs = result.get("documents", [[]])[0]
        metas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]
        passages: list[dict[str, Any]] = []
        for document, metadata, distance in zip(docs, metas, distances):
            if float(distance) > settings.rag_max_distance:
                continue
            citation_parts = [str(metadata.get("source", "Unknown source"))]
            if metadata.get("page"):
                citation_parts.append(f"page {metadata['page']}")
            if metadata.get("section") and not metadata.get("page"):
                citation_parts.append(f"section: {metadata['section']}")
            passages.append(
                {
                    "text": document,
                    "source": metadata.get("source", "Unknown source"),
                    "page": metadata.get("page"),
                    "section": metadata.get("section"),
                    "distance": float(distance),
                    "citation": ", ".join(citation_parts),
                }
            )
        return passages
