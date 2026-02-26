"""
Report model for crowdsourced disaster reports
"""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import String, Integer, Text, DateTime, JSON, ForeignKey, Enum
from sqlalchemy.orm import Mapped, mapped_column
from geoalchemy2 import Geography
import enum

from app.core.database import Base, GUID
from app.core.config import settings


def get_spatial_type(geometry_type: str, srid: int = 4326):
    """Helper to return appropriate spatial type based on database"""
    if settings.database_url.startswith("sqlite"):
        return Text # Fallback to Text for SQLite without Spatialite
    return Geography(geometry_type=geometry_type, srid=srid)


class ReportStatus(str, enum.Enum):
    """Report verification status"""
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"
    RESOLVED = "resolved"


class ReportType(str, enum.Enum):
    """Types of disaster reports"""
    FLOOD = "flood"
    FIRE = "fire"
    LANDSLIDE = "landslide"
    EARTHQUAKE_DAMAGE = "earthquake_damage"
    ROAD_BLOCKED = "road_blocked"
    EVACUATION_NEEDED = "evacuation_needed"
    MISSING_PERSON = "missing_person"
    OTHER = "other"


class Report(Base):
    """
    Crowdsourced disaster report from users
    Includes location, photos, and AI analysis results
    """
    
    __tablename__ = "reports"
    
    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True
    )
    
    # Reporter
    user_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    
    # Report type and content
    type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True
    )
    
    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )
    
    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True
    )
    
    # Location (PostGIS/Spatialite/Text Fallback)
    location = mapped_column(
        get_spatial_type("POINT", 4326),
        nullable=True
    )
    
    # Standard coordinate fallback for SQLite/non-PostGIS
    latitude: Mapped[Optional[float]] = mapped_column(nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(nullable=True)
    
    # Regional IDs
    province_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    regency_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    district_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    village_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    
    # Human Readable Names
    location_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    kelurahan: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    kecamatan: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    kota: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Address (reverse geocoded or full address)
    address: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True
    )
    
    # Media attachments
    photo_urls: Mapped[Optional[list]] = mapped_column(
        JSON,
        default=list,
        nullable=True
    )
    
    # AI Analysis Results
    ai_damage_analysis: Mapped[Optional[dict]] = mapped_column(
        JSON,
        nullable=True
    )
    """
    Example structure:
    {
        "damage_level": "severe",
        "confidence": 0.85,
        "detected_objects": ["collapsed_building", "debris"],
        "priority_score": 8,
        "estimated_affected": 50,
        "analyzed_at": "2024-01-01T00:00:00Z"
    }
    """
    
    ai_analyzed: Mapped[bool] = mapped_column(
        default=False
    )
    
    ai_verified: Mapped[bool] = mapped_column(
        default=False
    )
    
    # Status and verification
    status: Mapped[str] = mapped_column(
        String(20),
        default=ReportStatus.PENDING.value,
        index=True
    )
    
    verified_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        GUID(),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )
    
    verification_notes: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True
    )
    
    # Priority (1-10, higher = more urgent)
    priority: Mapped[int] = mapped_column(
        Integer,
        default=5
    )
    
    # Related zone (if any)
    zone_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("disaster_zones.id", ondelete="SET NULL"),
        nullable=True
    )
    
    # Response tracking
    response_status: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True
    )  # not_responded, in_progress, completed
    
    responded_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime,
        nullable=True
    )
    
    # Timestamps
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
        return f"<Report {self.id} - {self.type}>"
