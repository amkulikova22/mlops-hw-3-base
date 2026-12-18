import asyncio
import os
from dotenv import load_dotenv
from app.agent.engine import run_agent


async def main():
    load_dotenv()
    token = os.getenv("DOMAIN_TOKEN_ALICE")
    if not token:
        raise RuntimeError("Alice token is missing")
    result = await run_agent(
    user_message=(
        "Напомни, какую операционную систему предпочитает"
        "наша команда. Затем объясни, какой максимальный"
        "размер файла можно загрузить на нашем тарифе Team"
    ),
        token=token,
    )

    print("\nAGENT ANSWER")
    print(result["answer"])

    print("\nTOOLS TRACE")

    for item in result["trace"]:
        print(item)

    print("\nTOKEN USAGE")
    print(result["usage"])


if __name__ == "__main__":
    asyncio.run(main())