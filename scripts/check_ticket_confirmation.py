import asyncio
import os
import httpx
from dotenv import load_dotenv


BASE_URL = "http://127.0.0.1:8001"


async def main():
    load_dotenv()

    token = os.getenv("DOMAIN_TOKEN_ALICE")

    if not token:
        raise RuntimeError("Alice token is missing")

    headers = {
        "Authorization": f"Bearer {token}",
    }

    async with httpx.AsyncClient(
        base_url=BASE_URL,
        timeout=15,
    ) as client:

        print("\n1. PREPARING TICKET")

        response = await client.post(
            "/v1/ticket-proposals",
            headers=headers,
            json={
                "service_id": "upload",
                "subject": "Проверка подтверждения",
                "description": "Проблема с загрузкой файла",
                "priority": "P2",
            },
        )

        response.raise_for_status()
        proposal = response.json()

        print("Proposal ID:", proposal["proposal_id"])
        print("Status:", proposal["status"])
        print("Ticket created: NO")

        proposal_id = proposal["proposal_id"]
        content_hash = proposal["content_hash"]

        print("\n2. TESTING WRONG CONFIRMATION")

        wrong = await client.post(
            f"/v1/ticket-proposals/{proposal_id}/confirm",
            headers=headers,
            json={"content_hash": "0" * 64},
        )

        print("Wrong confirmation HTTP:", wrong.status_code)

        assert wrong.status_code == 409

        print("\n3. CONFIRMING CORRECT PROPOSAL")

        confirmation = {
            "content_hash": content_hash,
        }

        first = await client.post(
            f"/v1/ticket-proposals/{proposal_id}/confirm",
            headers=headers,
            json=confirmation,
        )

        first.raise_for_status()
        first_result = first.json()

        print("Created:", first_result["ticket"]["ticket_id"])
        print("Replayed:", first_result["replayed"])

        assert first_result["replayed"] is False

        print("\n4. REPEATING CONFIRMATION")

        second = await client.post(
            f"/v1/ticket-proposals/{proposal_id}/confirm",
            headers=headers,
            json=confirmation,
        )

        second.raise_for_status()
        second_result = second.json()

        print("Ticket:", second_result["ticket"]["ticket_id"])
        print("Replayed:", second_result["replayed"])

        assert second_result["replayed"] is True

        assert (
            first_result["ticket"]["ticket_id"]
            == second_result["ticket"]["ticket_id"]
        )

        print("\nSUCCESS: confirmation and idempotency verified")


if __name__ == "__main__":
    asyncio.run(main())