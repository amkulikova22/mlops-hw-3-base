import asyncio
from app.knowledge.search import search_knowledge


async def main():
    result = await search_knowledge(
        query="Какой максимальный размер файла на Team?",
        tenant_id="aurora",
        role="user",
    )

    print("\nSEARCH RESULTS")

    for item in result["results"]:
        print(
            item["document_id"],
            "version:",
            item["version"],
            "score:",
            round(item["score"], 4),
        )

        print(item["text"])
        print("---")

    print("\nBLOCKED DOCUMENTS")

    for item in result["blocked_untrusted"]:
        print(item)

    print("\nRETRIEVAL TRACE")

    for item in result["retrieval_trace"]:
        print(item)


if __name__ == "__main__":
    asyncio.run(main())