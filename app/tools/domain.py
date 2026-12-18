import httpx
DOMAIN_API_URL = "http://127.0.0.1:8001"

async def domain_get(path: str, token: str) -> dict:
    async with httpx.AsyncClient(
        base_url=DOMAIN_API_URL,
        timeout=10.0,
    ) as client:

        response = await client.get(
            path,
            headers={
                "Authorization": f"Bearer {token}"
            },
        )

        response.raise_for_status()
        return response.json()