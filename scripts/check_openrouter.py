import asyncio
from app.core.config import settings
from app.llm.client import create_llm_client


async def main():
    client = create_llm_client()

    try:
        print("Connecting to OpenRouter...")
        print(f"Model: {settings.openrouter_model}")

        response = await client.chat.completions.create(
            model=settings.openrouter_model,
            messages=[
                {
                    "role": "user",
                    "content": (
                        "Ответь одной короткой фразой"
                        "OpenRouter успешно подключен."
                    ),
                }
            ],
            temperature=0,
            max_tokens=80,
        )

        answer = response.choices[0].message.content

        print("\nSUCCESS!")
        print("Model response:", answer)

        if response.usage:
            print("Input tokens:", response.usage.prompt_tokens)
            print("Output tokens:", response.usage.completion_tokens)

    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())