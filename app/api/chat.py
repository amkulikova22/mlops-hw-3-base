import json
import uuid
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from app.agent.engine import run_agent_stream


router = APIRouter(tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=5000)


@router.post("/chat/stream")
async def chat_stream(body: ChatRequest, request: Request):

    authorization = request.headers.get("Authorization", "")

    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Authentication required")

    token = authorization[7:].strip()

    if not token:
        raise HTTPException(401, "Empty token")

    request_id = str(uuid.uuid4())

    async def generate():
        yield (
            "event: status\n"
            + "data: "
            + json.dumps(
                {"request_id": request_id, "status": "started"}
            )
            + "\n\n"
        )

        async for event in run_agent_stream(body.message, token):
            yield (
                f"event: {event['event']}\n"
                f"data: {json.dumps(event['data'], ensure_ascii=False)}\n\n"
            )

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )