"""
Alert schemas for emergency notifications
"""
from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field
from enum import Enum


class AlertSeverityEnum(str, Enum):
    EXTREME = "extreme"
    SEVERE = "severe"
    MODERATE = "moderate"
    MINOR = "minor"
    UNKNOWN = "unknown"


class AlertUrgencyEnum(str, Enum):
    IMMEDIATE = "immediate"
    EXPECTED = "expected"
    FUTURE = "future"
    PAST = "past"
    UNKNOWN = "unknown"


class AlertBase(BaseModel):
    """Base alert schema"""
    headline: str = Field(..., min_length=1, max_length=500)
    description: str = Field(..., min_length=1)
    severity: AlertSeverityEnum
    event_type: str = Field(..., pattern="^(flood|earthquake|landslide|fire|tsunami|other)$")


class AlertCreate(AlertBase):
    """Schema for creating an alert"""
    zone_id: Optional[int] = None
    urgency: AlertUrgencyEnum = AlertUrgencyEnum.IMMEDIATE
    certainty: str = Field(default="observed")
    instruction: Optional[str] = None
    expires_at: Optional[datetime] = None
    affected_areas: Optional[Dict[str, Any]] = None
    source: str = Field(default="system")
    metadata: Optional[Dict[str, Any]] = None


class AlertUpdate(BaseModel):
    """Schema for updating an alert"""
    headline: Optional[str] = Field(None, max_length=500)
    description: Optional[str] = None
    severity: Optional[AlertSeverityEnum] = None
    urgency: Optional[AlertUrgencyEnum] = None
    instruction: Optional[str] = None
    expires_at: Optional[datetime] = None
    status: Optional[str] = None  # actual, cancelled, etc.


class AlertResponse(BaseModel):
    """Schema for alert response"""
    id: int
    identifier: str
    zone_id: Optional[int] = None
    status: str
    msg_type: str
    scope: str
    severity: str
    urgency: str
    certainty: str
    headline: str
    description: str
    instruction: Optional[str] = None
    event_type: str
    ai_confidence: Optional[float] = None
    source: str
    effective_at: datetime
    expires_at: Optional[datetime] = None
    sent_at: datetime
    created_at: datetime
    
    class Config:
        from_attributes = True


class AlertCAP(BaseModel):
    """CAP (Common Alerting Protocol) format response"""
    identifier: str
    sender: str = "disaster-app@example.com"
    sent: str  # ISO format datetime
    status: str
    msgType: str
    scope: str
    info: Dict[str, Any]


class AlertStreamMessage(BaseModel):
    """WebSocket stream message format"""
    type: str = "alert"
    action: str  # new, update, cancel
    data: AlertResponse
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class AlertQuery(BaseModel):
    """Query parameters for alerts"""
    zone_id: Optional[int] = None
    severity: Optional[AlertSeverityEnum] = None
    event_type: Optional[str] = None
    active_only: bool = True
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
