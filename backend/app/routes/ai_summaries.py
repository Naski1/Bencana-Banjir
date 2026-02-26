from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.core.database import get_db
from app.models.ai_summary import AISummary
from app.schemas.report import AISummaryResponse # Need to make sure this schema exists

router = APIRouter(prefix="/ai-summaries", tags=["📊 Ringkasan AI"])

@router.get("/", response_model=List[AISummaryResponse])
async def list_ai_summaries(
    db: AsyncSession = Depends(get_db)
):
    """
    Get all AI summaries.
    """
    stmt = select(AISummary).order_by(desc(AISummary.updated_at))
    result = await db.execute(stmt)
    summaries = result.scalars().all()
    return summaries

@router.get("/{location_name}", response_model=AISummaryResponse)
async def get_ai_summary(
    location_name: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Get AI summary for a specific location.
    """
    stmt = select(AISummary).where(AISummary.location_name == location_name)
    result = await db.execute(stmt)
    summary = result.scalar_one_or_none()
    
    if not summary:
        raise HTTPException(status_code=404, detail="Ringkasan tidak ditemukan")
        
    return summary
