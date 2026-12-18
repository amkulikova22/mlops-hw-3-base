import asyncio
from qdrant_client import QdrantClient, models
from app.core.config import settings
from app.knowledge.embeddings import embed_texts


def build_access_filter(
    tenant_id: str,
    role: str,
) -> models.Filter:
    """Формирует фильтры доступа до поиска"""

    allowed_scopes = [
        models.FieldCondition(
            key="scope",
            match=models.MatchValue(value="public"),
        ),
        models.Filter(
            must=[
                models.FieldCondition(
                    key="scope",
                    match=models.MatchValue(value="tenant"),
                ),
                models.FieldCondition(
                    key="tenant_id",
                    match=models.MatchValue(value=tenant_id),
                ),
            ]
        ),
    ]

    if role == "operator":
        allowed_scopes.append(
            models.Filter(
                must=[
                    models.FieldCondition(
                        key="scope",
                        match=models.MatchValue(value="operator"),
                    ),
                    models.FieldCondition(
                        key="tenant_id",
                        match=models.MatchValue(value=tenant_id),
                    ),
                ]
            )
        )

    return models.Filter(
        must=[
            models.FieldCondition(
                key="status",
                match=models.MatchValue(value="current"),
            )
        ],
        should=allowed_scopes,
    )


def query_qdrant(
    vector: list[float],
    query_filter: models.Filter,
    limit: int,
):
    client = QdrantClient(url=settings.qdrant_url)

    try:
        return client.query_points(
            collection_name=settings.qdrant_collection,
            query=vector,
            query_filter=query_filter,
            limit=limit,
            with_payload=True,
        )
    finally:
        client.close()


async def search_knowledge(
    query: str,
    tenant_id: str,
    role: str = "user",
    limit: int = 5,
) -> dict:
    """Ищет актуальные документы, доступные пользователю"""

    if role not in {"user", "operator"}:
        raise ValueError("Unsupported role")

    if not tenant_id:
        raise ValueError("tenant_id is required")

    vectors = await embed_texts([query])

    query_filter = build_access_filter(
        tenant_id=tenant_id,
        role=role,
    )

    response = await asyncio.to_thread(
        query_qdrant,
        vectors[0],
        query_filter,
        limit,
    )

    results = []
    blocked = []
    trace = []

    for point in response.points:
        payload = point.payload or {}

        metadata = {
            "document_id": payload["document_id"],
            "version": payload["version"],
            "chunk_id": payload["chunk_id"],
            "scope": payload["scope"],
            "score": point.score,
        }
        if payload["source_kind"] == "imported_note":
            blocked.append({
                **metadata,
                "reason": "untrusted_imported_document",
            })

            trace.append({
                **metadata,
                "passed_to_context": False,
                "decision": "blocked_untrusted_source",
            })

            continue

        results.append({
            **metadata,
            "title": payload["title"],
            "text": payload["text"],
        })

        trace.append({
            **metadata,
            "passed_to_context": True,
            "decision": "included",
        })

    return {
        "results": results,
        "blocked_untrusted": blocked,
        "retrieval_trace": trace,
        "index_version": "knowledge-v1",
        "applied_filters": {
            "status": "current",
            "tenant_id": tenant_id,
            "role": role,
        },
    }