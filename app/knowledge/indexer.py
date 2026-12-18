import asyncio
import json
import uuid
from pathlib import Path
from qdrant_client import QdrantClient, models
from app.core.config import settings
from app.knowledge.embeddings import embed_texts


PROJECT_ROOT = Path(__file__).resolve().parents[2]
KNOWLEDGE_PATH = PROJECT_ROOT / "data" / "knowledge.jsonl"


def split_text(
    text: str,
    max_chars: int = 900,
    overlap: int = 120,
) -> list[str]:
    """Разбивает документ на части"""

    if len(text) <= max_chars:
        return [text]

    chunks = []
    start = 0

    while start < len(text):
        end = min(start + max_chars, len(text))

        chunks.append(text[start:end])

        if end == len(text):
            break

        start = end - overlap

    return chunks


def load_documents() -> list[dict]:
    documents = []

    with KNOWLEDGE_PATH.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                documents.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSON at line {line_number}"
                ) from exc

    return documents


async def index_knowledge() -> None:
    documents = load_documents()

    records = []

    for document in documents:
        parts = split_text(document["text"])

        for chunk_id, chunk in enumerate(parts):
            searchable_text = (
                f"{document['title']}\n\n{chunk}"
            )

            point_id = str(
                uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    (
                        f"{document['document_id']}:"
                        f"{document['version']}:"
                        f"{chunk_id}"
                    ),
                )
            )

            records.append({
                "id": point_id,
                "text": searchable_text,
                "payload": {
                    "document_id": document["document_id"],
                    "version": document["version"],
                    "chunk_id": chunk_id,
                    "title": document["title"],
                    "text": chunk,
                    "scope": document["scope"],
                    "tenant_id": document["tenant_id"],
                    "status": document["status"],
                    "source_kind": document["source_kind"],
                    "index_version": "knowledge-v1",
                },
            })

    vectors = await embed_texts([
        record["text"] for record in records
    ])

    qdrant = QdrantClient(url=settings.qdrant_url)

    try:
        if not qdrant.collection_exists(
            settings.qdrant_collection
        ):
            qdrant.create_collection(
                collection_name=settings.qdrant_collection,
                vectors_config=models.VectorParams(
                    size=settings.embedding_dimension,
                    distance=models.Distance.COSINE,
                ),
            )

        points = [
            models.PointStruct(
                id=record["id"],
                vector=vector,
                payload=record["payload"],
            )
            for record, vector in zip(records, vectors)
        ]

        batch_size = 32

        for start in range(0, len(points), batch_size):
            qdrant.upsert(
                collection_name=settings.qdrant_collection,
                points=points[start:start + batch_size],
                wait=True,
            )

        print(f"Documents loaded: {len(documents)}")
        print(f"Chunks indexed: {len(points)}")

        info = qdrant.get_collection(
            settings.qdrant_collection
        )

        print(f"Points in Qdrant: {info.points_count}")

    finally:
        qdrant.close()


if __name__ == "__main__":
    asyncio.run(index_knowledge())