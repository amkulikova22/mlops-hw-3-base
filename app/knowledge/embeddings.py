from app.core.config import settings
from app.llm.client import create_llm_client


async def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []

    client = create_llm_client()

    try:
        response = await client.embeddings.create(
            model=settings.openrouter_embedding_model,
            input=texts,
        )

        items = sorted(response.data, key=lambda x: x.index)

        vectors = [
            list(item.embedding)
            for item in items
        ]

        for vector in vectors:
            if len(vector) != settings.embedding_dimension:
                raise ValueError(
                    f"Expected {settings.embedding_dimension} dimensions, "
                    f"got {len(vector)}"
                )

        return vectors

    finally:
        await client.close()
