import asyncio
import os
import httpx
from dotenv import load_dotenv
from app.db.session import SessionLocal
from app.agent.memory import save_fact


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
        result = await save_fact(
            session=session,
            user_id=identity["user_id"],
            tenant_id=identity["tenant_id"],
            content="Наша команда предпочитает инструкции для Linux",
        )

        print("Saved preference:", result)


if __name__ == "__main__":
    asyncio.run(main())