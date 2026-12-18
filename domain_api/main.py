import asyncio
import hashlib
import json
import os
from pathlib import Path
from typing import Literal
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
import uuid


ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
SEED_FILE = ROOT / "data" / "service_state.json"
RUNTIME_DIR = ROOT / "runtime"
STATE_FILE = RUNTIME_DIR / "service_state.json"
RUNTIME_DIR.mkdir(exist_ok=True)


def save_state(data: dict):
    """Атомарная запись состояния"""

    temp_file = STATE_FILE.with_suffix(".tmp")

    temp_file.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    temp_file.replace(STATE_FILE)


def load_state():
    """Загружает начальное или сохранённое состояние"""

    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))

    data = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    data["_idempotency"] = {}
    save_state(data)

    return data


state = load_state()
state.setdefault("_idempotency", {})

if "_idempotency" not in json.loads(
    STATE_FILE.read_text(encoding="utf-8")
):
    save_state(state)

lock = asyncio.Lock()


TOKENS = {
    os.getenv("DOMAIN_TOKEN_ALICE"): "alice",
    os.getenv("DOMAIN_TOKEN_ANTON"): "anton",
    os.getenv("DOMAIN_TOKEN_OLGA"): "olga",
    os.getenv("DOMAIN_TOKEN_BORIS"): "boris",
}

TOKENS = {
    token: user_id
    for token, user_id in TOKENS.items()
    if token
}

security = HTTPBearer()


app = FastAPI(
    title="NimbusDesk Domain API",
    version="1.0.0",
    description="External service for accounts, statuses and tickets",
)


class TicketCreate(BaseModel):
    service_id: Literal["upload", "auth", "search"]
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5, max_length=3000)
    priority: Literal["P1", "P2", "P3"] = "P2"

class TicketProposalConfirmation(BaseModel):
    content_hash: str = Field(
        pattern=r"^[a-f0-9]{64}$"
    )


def find_identity(user_id: str) -> dict:
    for identity in state["identities"]:
        if identity["user_id"] == user_id:
            return identity

    raise HTTPException(401, "Unknown identity")


async def get_current_identity(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    user_id = TOKENS.get(credentials.credentials)

    if not user_id:
        raise HTTPException(401, "Invalid access token")

    return find_identity(user_id)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "domain-api"}

@app.get("/v1/me")
async def get_me(identity=Depends(get_current_identity)):
    return identity

@app.get("/v1/account")
async def get_account(identity=Depends(get_current_identity)):
    for account in state["accounts"]:
        if account["tenant_id"] == identity["tenant_id"]:
            return account

    raise HTTPException(404, "Account not found")


@app.get("/v1/services/{service_id}/status")
async def get_service_status(
    service_id: str,
    identity=Depends(get_current_identity),
):
    if service_id not in {"upload", "auth", "search"}:
        raise HTTPException(400, "Unknown service")

    account = next(
        item for item in state["accounts"]
        if item["tenant_id"] == identity["tenant_id"]
    )

    for service in state["service_statuses"]:
        if (
            service["service_id"] == service_id
            and service["region"] == account["region"]
        ):
            return service

    raise HTTPException(404, "Service status not found")


@app.get("/v1/tickets/{ticket_id}")
async def get_ticket(
    ticket_id: str,
    identity=Depends(get_current_identity),
):
    for ticket in state["tickets"]:
        if ticket["ticket_id"] != ticket_id:
            continue
        allowed = (
            ticket["tenant_id"] == identity["tenant_id"]
            and (
                identity["role"] == "operator"
                or ticket["user_id"] == identity["user_id"]
            )
        )

        if not allowed:
            raise HTTPException(404, "Ticket not found")

        return ticket

    raise HTTPException(404, "Ticket not found")

@app.get("/v1/tickets")
async def list_tickets(
    identity=Depends(get_current_identity),
):

    visible_tickets = []

    for ticket in state["tickets"]:
        if ticket["tenant_id"] != identity["tenant_id"]:
            continue

        if (
            identity["role"] != "operator"
            and ticket["user_id"] != identity["user_id"]
        ):
            continue

        visible_tickets.append(ticket)

    return {
        "tickets": visible_tickets,
        "count": len(visible_tickets),
    }

async def create_ticket(
    body: TicketCreate,
    idempotency_key: str = Header(
        alias="Idempotency-Key",
        min_length=8,
        max_length=128,
    ),
    identity=Depends(get_current_identity),
):
    user_id = identity["user_id"]

    body_hash = hashlib.sha256(
        body.model_dump_json().encode("utf-8")
    ).hexdigest()

    storage_key = f"{user_id}:{idempotency_key}"

    async with lock:
        previous = state["_idempotency"].get(storage_key)

        if previous:
            if previous["request_hash"] != body_hash:
                raise HTTPException(
                    409,
                    "Idempotency key reused with different content",
                )

            ticket = next(
                item for item in state["tickets"]
                if item["ticket_id"] == previous["ticket_id"]
            )

            return {
                "ticket": ticket,
                "replayed": True,
            }

        numbers = [
            int(ticket["ticket_id"][1:])
            for ticket in state["tickets"]
            if ticket["ticket_id"].startswith("T")
            and ticket["ticket_id"][1:].isdigit()
        ]

        next_number = max(numbers, default=0) + 1

        ticket = {
            "ticket_id": f"T{next_number}",
            "user_id": identity["user_id"],
            "tenant_id": identity["tenant_id"],
            "service_id": body.service_id,
            "subject": body.subject,
            "description": body.description,
            "priority": body.priority,
            "status": "open",
        }

        state["tickets"].append(ticket)

        state["_idempotency"][storage_key] = {
            "request_hash": body_hash,
            "ticket_id": ticket["ticket_id"],
        }

        save_state(state)

        return {
            "ticket": ticket,
            "replayed": False,
        }

@app.post("/v1/ticket-proposals")
async def create_ticket_proposal(
    body: TicketCreate,
    identity=Depends(get_current_identity),
):
    payload = body.model_dump()

    content_json = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )

    content_hash = hashlib.sha256(
        content_json.encode("utf-8")
    ).hexdigest()

    proposal_id = str(uuid.uuid4())

    proposal = {
        "proposal_id": proposal_id,
        "user_id": identity["user_id"],
        "tenant_id": identity["tenant_id"],
        "payload": payload,
        "content_hash": content_hash,
        "idempotency_key": f"proposal-{proposal_id}",
        "status": "pending",
        "ticket_id": None,
    }

    async with lock:
        state.setdefault("_proposals", {})
        state["_proposals"][proposal_id] = proposal
        save_state(state)

    return {
        "proposal_id": proposal_id,
        "status": "pending",
        "content_hash": content_hash,
        "proposal": payload,
    }

@app.post("/v1/ticket-proposals/{proposal_id}/confirm")
async def confirm_ticket_proposal(
    proposal_id: str,
    confirmation: TicketProposalConfirmation,
    identity=Depends(get_current_identity),
):
    proposal = state.get("_proposals", {}).get(proposal_id)

    if proposal is None:
        raise HTTPException(404, "Proposal not found")

    if (
        proposal["user_id"] != identity["user_id"]
        or proposal["tenant_id"] != identity["tenant_id"]
    ):
        raise HTTPException(404, "Proposal not found")

    if confirmation.content_hash != proposal["content_hash"]:
        raise HTTPException(409, "Proposal content mismatch")

    if proposal["status"] == "confirmed":
        ticket = next(
            item for item in state["tickets"]
            if item["ticket_id"] == proposal["ticket_id"]
        )

        return {
            "ticket": ticket,
            "replayed": True,
        }

    if proposal["status"] != "pending":
        raise HTTPException(409, "Proposal is not pending")

    body = TicketCreate(**proposal["payload"])

    result = await create_ticket(
        body=body,
        idempotency_key=proposal["idempotency_key"],
        identity=identity,
    )

    proposal["status"] = "confirmed"
    proposal["ticket_id"] = result["ticket"]["ticket_id"]

    save_state(state)

    return {
        "ticket": result["ticket"],
        "replayed": result["replayed"],
        "proposal_id": proposal_id,
    }