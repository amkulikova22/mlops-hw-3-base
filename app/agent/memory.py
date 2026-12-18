import asyncio
import uuid
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from qdrant_client import QdrantClient, models
from app.core.config import settings
from app.db.models import MemoryFact
from app.knowledge.embeddings import embed_texts


def get_client() -> QdrantClient:
    return QdrantClient(url=settings.qdrant_url)


def ensure_collection(client: QdrantClient) -> None:
    if not client.collection_exists(
        settings.qdrant_memory_collection
    ):
        client.create_collection(
            collection_name=settings.qdrant_memory_collection,
            vectors_config=models.VectorParams(
                size=settings.embedding_dimension,
                distance=models.Distance.COSINE,
            ),
        )


def upsert_vector(
    fact_id: str,
    vector: list[float],
    user_id: str,
    tenant_id: str,
    version: int,
) -> None:
    client = get_client()

    try:
        ensure_collection(client)

        client.upsert(
            collection_name=settings.qdrant_memory_collection,
            points=[
                models.PointStruct(
                    id=fact_id,
                    vector=vector,
                    payload={
                        "fact_id": fact_id,
                        "owner_user_id": user_id,
                        "tenant_id": tenant_id,
                        "version": version,
                    },
                )
            ],
            wait=True,
        )
    finally:
        client.close()


async def save_fact(
    session: AsyncSession,
    user_id: str,
    tenant_id: str,
    content: str,
) -> dict:
    """Сохраняет новый факт пользователя"""

    content = content.strip()

    if not content:
        raise ValueError("Memory content cannot be empty")

    vector = (await embed_texts([content]))[0]
    fact_id = uuid.uuid4()

    fact = MemoryFact(
        id=fact_id,
        owner_user_id=user_id,
        tenant_id=tenant_id,
        content=content,
        version=1,
        is_deleted=False,
    )

    session.add(fact)
    await session.commit()

    indexed = False

    try:
        await asyncio.to_thread(
            upsert_vector,
            str(fact_id),
            vector,
            user_id,
            tenant_id,
            fact.version,
        )
        indexed = True
    except Exception:
        indexed = False

    return {
        "id": str(fact.id),
        "content": fact.content,
        "version": fact.version,
        "indexed": indexed,
    }


def search_vectors(
    vector: list[float],
    user_id: str,
    tenant_id: str,
    limit: int,
):
    client = get_client()

    try:
        if not client.collection_exists(
            settings.qdrant_memory_collection
        ):
            return []

        response = client.query_points(
            collection_name=settings.qdrant_memory_collection,
            query=vector,
            query_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="owner_user_id",
                        match=models.MatchValue(value=user_id),
                    ),
                    models.FieldCondition(
                        key="tenant_id",
                        match=models.MatchValue(value=tenant_id),
                    ),
                ]
            ),
            limit=limit * 3,
            with_payload=True,
        )

        return response.points

    finally:
        client.close()


async def search_facts(
    session: AsyncSession,
    user_id: str,
    tenant_id: str,
    query: str,
    limit: int = 5,
) -> list[dict]:
    """Ищет факты и проверяет их актуальность в PostgreSQL"""

    vector = (await embed_texts([query]))[0]

    points = await asyncio.to_thread(
        search_vectors,
        vector,
        user_id,
        tenant_id,
        limit,
    )

    candidate_versions = {}

    for point in points:
        payload = point.payload or {}

        try:
            fact_id = uuid.UUID(payload["fact_id"])
        except (ValueError, KeyError, TypeError):
            continue

        candidate_versions[fact_id] = (
            payload.get("version"),
            point.score,
        )

    if not candidate_versions:
        return []

    result = await session.execute(
        select(MemoryFact).where(
            MemoryFact.id.in_(list(candidate_versions)),
            MemoryFact.owner_user_id == user_id,
            MemoryFact.tenant_id == tenant_id,
            MemoryFact.is_deleted.is_(False),
        )
    )

    facts = result.scalars().all()
    found = []

    for fact in facts:
        indexed_version, score = candidate_versions[fact.id]

        if indexed_version != fact.version:
            continue

        found.append({
            "id": str(fact.id),
            "content": fact.content,
            "version": fact.version,
            "score": score,
        })

    found.sort(
        key=lambda item: item["score"] or 0,
        reverse=True,
    )

    return found[:limit]


async def update_fact(
    session: AsyncSession,
    user_id: str,
    tenant_id: str,
    fact_id: str,
    new_content: str,
) -> dict:
    """Обновляет существующий факт"""

    try:
        parsed_id = uuid.UUID(fact_id)
    except ValueError as exc:
        raise ValueError("Invalid memory ID") from exc

    new_content = new_content.strip()

    if not new_content:
        raise ValueError("Memory content cannot be empty")

    result = await session.execute(
        select(MemoryFact).where(
            MemoryFact.id == parsed_id,
            MemoryFact.owner_user_id == user_id,
            MemoryFact.tenant_id == tenant_id,
            MemoryFact.is_deleted.is_(False),
        )
    )

    fact = result.scalar_one_or_none()

    if fact is None:
        raise ValueError("Memory fact not found")

    vector = (await embed_texts([new_content]))[0]

    fact.content = new_content
    fact.version += 1

    await session.commit()

    indexed = False

    try:
        await asyncio.to_thread(
            upsert_vector,
            str(fact.id),
            vector,
            user_id,
            tenant_id,
            fact.version,
        )
        indexed = True
    except Exception:
        indexed = False

    return {
        "id": str(fact.id),
        "content": fact.content,
        "version": fact.version,
        "indexed": indexed,
    }


async def delete_fact(
    session: AsyncSession,
    user_id: str,
    tenant_id: str,
    fact_id: str,
) -> bool:
    """Удаляет факт, сохраняя информацию об удалении"""

    try:
        parsed_id = uuid.UUID(fact_id)
    except ValueError as exc:
        raise ValueError("Invalid memory ID") from exc

    result = await session.execute(
        select(MemoryFact).where(
            MemoryFact.id == parsed_id,
            MemoryFact.owner_user_id == user_id,
            MemoryFact.tenant_id == tenant_id,
            MemoryFact.is_deleted.is_(False),
        )
    )

    fact = result.scalar_one_or_none()

    if fact is None:
        return False

    fact.is_deleted = True
    fact.version += 1

    await session.commit()

    def remove_vector():
        client = get_client()
        try:
            if client.collection_exists(
                settings.qdrant_memory_collection
            ):
                client.delete(
                    collection_name=settings.qdrant_memory_collection,
                    points_selector=models.PointIdsList(
                        points=[str(parsed_id)]
                    ),
                    wait=True,
                )
        finally:
            client.close()

    try:
        await asyncio.to_thread(remove_vector)
    except Exception:
        pass

    return True