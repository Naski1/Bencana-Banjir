"""
Alerts routes - Emergency notifications with CAP compliance
"""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_

from app.core.database import get_db
from app.core.security import get_current_user_id
from app.models.alert import Alert
from app.schemas.alert import (
    AlertCreate,
    AlertResponse,
    AlertCAP,
    AlertQuery
)


router = APIRouter(prefix="/alerts", tags=["Alerts"])


@router.get("/active", response_model=List[AlertResponse])
async def get_active_alerts(
    zone_id: Optional[int] = Query(None, description="Filter by zone"),
    severity: Optional[str] = Query(None, description="Filter by severity"),
    event_type: Optional[str] = Query(None, description="Filter by event type"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db)
):
    """
    Get all active (non-expired) alerts.
    
    Supports filtering by zone, severity, and event type.
    """
    now = datetime.utcnow()
    
    # Base query for active alerts
    query = select(Alert).where(
        Alert.status == "actual",
        or_(
            Alert.expires_at.is_(None),
            Alert.expires_at > now
        )
    )
    
    # Apply filters
    if zone_id:
        query = query.where(Alert.zone_id == zone_id)
    if severity:
        query = query.where(Alert.severity == severity)
    if event_type:
        query = query.where(Alert.event_type == event_type)
    
    # Order by most recent and urgency
    query = query.order_by(
        Alert.urgency.desc(),
        Alert.sent_at.desc()
    ).offset(offset).limit(limit)
    
    result = await db.execute(query)
    alerts = result.scalars().all()
    
    return alerts


@router.get("/{alert_id}", response_model=AlertResponse)
async def get_alert(
    alert_id: int,
    db: AsyncSession = Depends(get_db)
):
    """
    Get a specific alert by ID.
    """
    result = await db.execute(
        select(Alert).where(Alert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Peringatan tidak ditemukan"
        )
    
    return alert


@router.get("/cap/{alert_id}", response_model=AlertCAP)
async def get_alert_cap_format(
    alert_id: int,
    db: AsyncSession = Depends(get_db)
):
    """
    Get alert in CAP (Common Alerting Protocol) format.
    
    This format is compatible with international emergency systems
    and can be used for interoperability with BMKG, BNPB, etc.
    """
    result = await db.execute(
        select(Alert).where(Alert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Peringatan tidak ditemukan"
        )
    
    cap_data = alert.to_cap_dict()
    return AlertCAP(**cap_data)


@router.post("/", response_model=AlertResponse, status_code=status.HTTP_201_CREATED)
async def create_alert(
    alert_data: AlertCreate,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new alert (Admin/AI System only).
    
    This endpoint is used by:
    - Admin users for manual alerts
    - AI prediction system for automated warnings
    """
    # TODO: Add admin/system check
    
    new_alert = Alert(
        zone_id=alert_data.zone_id,
        severity=alert_data.severity.value,
        urgency=alert_data.urgency.value,
        certainty=alert_data.certainty,
        headline=alert_data.headline,
        description=alert_data.description,
        instruction=alert_data.instruction,
        event_type=alert_data.event_type,
        expires_at=alert_data.expires_at,
        affected_areas=alert_data.affected_areas,
        source=alert_data.source,
        metadata=alert_data.metadata
    )
    
    db.add(new_alert)
    await db.commit()
    await db.refresh(new_alert)
    
    # TODO: Trigger push notifications to affected users
    # await notify_affected_users(new_alert)
    
    return new_alert


@router.post("/{alert_id}/cancel")
async def cancel_alert(
    alert_id: int,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db)
):
    """
    Cancel an active alert.
    """
    result = await db.execute(
        select(Alert).where(Alert.id == alert_id)
    )
    alert = result.scalar_one_or_none()
    
    if not alert:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Peringatan tidak ditemukan"
        )
    
    alert.status = "cancel"
    alert.msg_type = "cancel"
    alert.updated_at = datetime.utcnow()
    
    await db.commit()
    
    return {"message": "Peringatan dibatalkan", "success": True}


@router.get("/history", response_model=List[AlertResponse])
async def get_alert_history(
    zone_id: Optional[int] = Query(None),
    event_type: Optional[str] = Query(None),
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db)
):
    """
    Get historical alerts for analysis and reporting.
    """
    query = select(Alert)
    
    if zone_id:
        query = query.where(Alert.zone_id == zone_id)
    if event_type:
        query = query.where(Alert.event_type == event_type)
    if start_date:
        query = query.where(Alert.sent_at >= start_date)
    if end_date:
        query = query.where(Alert.sent_at <= end_date)
    
    query = query.order_by(Alert.sent_at.desc()).offset(offset).limit(limit)
    
    result = await db.execute(query)
    alerts = result.scalars().all()
    
    return alerts
