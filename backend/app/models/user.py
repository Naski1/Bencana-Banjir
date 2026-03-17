"""
User model for authentication and profile management
"""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import String, Text, Boolean, DateTime, JSON, Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from geoalchemy2 import Geography

from app.core.database import Base, GUID
from app.core.config import settings


def get_spatial_type(geometry_type: str, srid: int = 4326):
    """Helper to return appropriate spatial type based on database"""
    if settings.database_url.startswith("sqlite"):
        return Text # Fallback to Text for SQLite without Spatialite
    return Geography(geometry_type=geometry_type, srid=srid)


class User(Base):
    """User model with location and emergency contact info"""
    
    __tablename__ = "users"
    
    id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        primary_key=True,
        default=uuid.uuid4
    )
    
    # Authentication
    phone: Mapped[str] = mapped_column(
        String(20),
        unique=True,
        index=True,
        nullable=False
    )
    email: Mapped[Optional[str]] = mapped_column(
        String(255),
        unique=True,
        index=True,
        nullable=True
    )
    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )
    
    # Profile
    full_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True
    )
    
    # Push notification
    device_token: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True
    )
    
    # Location (PostGIS/Spatialite/Text Fallback)
    location = mapped_column(
        get_spatial_type("POINT", 4326),
        nullable=True
    )
    
    # Emergency contact info
    emergency_contact: Mapped[Optional[dict]] = mapped_column(
        JSON,
        default=dict,
        nullable=True
    )
    
    # Status
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True
    )
    role: Mapped[str] = mapped_column(
        String(20),
        default="user",
        nullable=False,
        index=True
    )
    
    # Regional Mapping (User Registration)
    province_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    regency_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    district_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    village_id: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    
    # Enriched Regional Names
    province_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    regency_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    district_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    village_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    full_address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Assignment
    assigned_zone_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("disaster_zones.id", ondelete="SET NULL"),
        nullable=True
    )
    assigned_shelter_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("shelters.id", ondelete="SET NULL"),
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
    last_location_update: Mapped[Optional[datetime]] = mapped_column(
        DateTime,
        nullable=True
    )
    
    def __repr__(self):
        return f"<User {self.phone}>"
