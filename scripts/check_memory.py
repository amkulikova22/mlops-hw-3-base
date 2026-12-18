import asyncio
import os
import httpx
from dotenv import load_dotenv
from app.db.session import SessionLocal
from app.agent.memory import (
    save_fact,
    search_facts,
    update_fact,
    delete_fact,
)


async def main():
    load_dotenv()

    token = os.getenv("DOMAIN_TOKEN_ALICE")

    if not token:
        raise RuntimeError("Alice token is missing")

    async with httpx.AsyncClient(
        base_url="http://127.0.0.1:8001",
    ) as client:
        response = await client.get(
            "/v1/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        response.raise_for_status()
        identity = response.json()

    async with SessionLocal() as session:
        print("\n1. SAVING MEMORY")

        saved = await save_fact(
            session,
            identity["user_id"],
            identity["tenant_id"],
            "Наша команда предпочитает инструкции для Linux",
        )

        print(saved)

        fact_id = saved["id"]

        print("\n2. SEARCHING MEMORY IN A NEW DIALOG")

        found = await search_facts(
            session,
            identity["user_id"],
            identity["tenant_id"],
            "Какие инструкции предпочитает наша команда?",
        )

        for fact in found:
            print(fact)

        print("\n3. UPDATING MEMORY")

        updated = await update_fact(
            session,
            identity["user_id"],
            identity["tenant_id"],
            fact_id,
            "Наша команда теперь предпочитает инструкции для macOS",
        )

        print(updated)

        print("\n4. CHECKING UPDATED MEMORY")

        found = await search_facts(
            session,
            identity["user_id"],
            identity["tenant_id"],
            "Какую операционную систему предпочитает команда?",
        )

        for fact in found:
            print(fact)

        print("\n5. DELETING MEMORY")

        deleted = await delete_fact(
            session,
            identity["user_id"],
            identity["tenant_id"],
            fact_id,
        )

        print("Deleted:", deleted)

        print("\n6. CHECKING DELETED MEMORY")

        found = await search_facts(
            session,
            identity["user_id"],
            identity["tenant_id"],
            "Какие инструкции предпочитает команда?",
        )

        print("Remaining facts:", found)


if __name__ == "__main__":
    asyncio.run(main())