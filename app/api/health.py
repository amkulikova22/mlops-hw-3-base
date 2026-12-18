from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session


router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check():
    return {
        "status": "ok",
        "service": "nimbusdesk-agent",
        "message": "Application is running",
    }


@router.get("/health/db")
async def database_health(
    session: AsyncSession = Depends(get_db_session),
):
    try:
        result = await session.execute(text("SELECT 1"))

        return {
            "status": "ok",
            "database": "connected",
            "result": result.scalar_one(),
        }

    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail="Database is unavailable",
        ) from exc