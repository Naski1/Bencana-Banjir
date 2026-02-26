"""
Alert model for emergency notifications with CAP compliance
"""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import String, Integer, Text, DateTime, Float, JSON, ForeignKey, Enum
from sqlalchemy.orm import Mapped, mapped_column, relationship
import enum

from app.core.database import Base


class AlertSeverity(str, enum.Enum):
    """Alert severity levels (CAP compliant)"""
    EXTREME = "extreme"
    SEVERE = "severe"
    MODERATE = "moderate"
    MINOR = "minor"
    UNKNOWN = "unknown"


class AlertStatus(str, enum.Enum):
    """Alert status (CAP compliant)"""
    ACTUAL = "actual"
    EXERCISE = "exercise"
    SYSTEM = "system"
    TEST = "test"
    DRAFT = "draft"


class AlertUrgency(str, enum.Enum):
    """Alert urgency (CAP compliant)"""
    IMMEDIATE = "immediate"
    EXPECTED = "expected"
    FUTURE = "future"
    PAST = "past"
    UNKNOWN = "unknown"


class Alert(Base):
    """
    Alert model following CAP (Common Alerting Protocol) structure
    for interoperability with national/international systems
    """
    
    __tablename__ = "alerts"
    
    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True
    )
    
    # CAP Identifier
    identifier: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        default=lambda: f"alert-{uuid.uuid4().hex[:12]}"
    )
    
    # Reference to disaster zone
    zone_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("disaster_zones.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )
    
    # CAP Core Fields
    status: Mapped[str] = mapped_column(
        String(20),
        default=AlertStatus.ACTUAL.value
    )
    
    msg_type: Mapped[str] = mapped_column(
        String(20),
        default="alert"  # alert, update, cancel, ack, error
    )
    
    scope: Mapped[str] = mapped_column(
        String(20),
        default="public"  # public, restricted, private
    )
    
    # Alert Content
    severity: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        index=True
    )
    
    urgency: Mapped[str] = mapped_column(
        String(20),
        default=AlertUrgency.IMMEDIATE.value
    )
    
    certainty: Mapped[str] = mapped_column(
        String(20),
        default="observed"  # observed, likely, possible, unlikely, unknown
    )
    
    # Message content
    headline: Mapped[str] = mapped_column(
        String(500),
        nullable=False
    )
    
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )
    
    instruction: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True
    )
    
    # Disaster type
    event_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )  # flood, earthquake, etc.
    
    # AI Data
    ai_confidence: Mapped[Optional[float]] = mapped_column(
        Float,
        nullable=True
    )
    ai_model_version: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True
    )
    
    # Additional metadata
    alert_metadata: Mapped[Optional[dict]] = mapped_column(
        JSON,
        default=dict,
        nullable=True
    )
    
    # Affected area (optional - GeoJSON format in metadata)
    affected_areas: Mapped[Optional[dict]] = mapped_column(
        JSON,
        nullable=True
    )
    
    # Source information
    source: Mapped[str] = mapped_column(
        String(100),
        default="system"
    )  # system, bmkg, user_report, ai_prediction
    
    # Expiration
    effective_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime,
        nullable=True
    )
    
    # Timestamps
    sent_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow
    )
    
    def __repr__(self):
        return f"<Alert {self.identifier} - {self.severity}>"
    
    def to_cap_dict(self) -> dict:
        """Export alert in CAP-compatible format"""
        return {
            "identifier": self.identifier,
            "sender": "disaster-app@example.com",
            "sent": self.sent_at.isoformat() if self.sent_at else None,
            "status": self.status,
            "msgType": self.msg_type,
            "scope": self.scope,
            "info": {
                "event": self.event_type,
                "urgency": self.urgency,
                "severity": self.severity,
                "certainty": self.certainty,
                "headline": self.headline,
                "description": self.description,
                "instruction": self.instruction,
                "effective": self.effective_at.isoformat() if self.effective_at else None,
                "expires": self.expires_at.isoformat() if self.expires_at else None,
            }
        }
