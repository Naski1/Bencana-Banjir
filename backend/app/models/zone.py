"""
Disaster Zone model with geospatial support
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import String, Integer, Text, DateTime, JSON, CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from geoalchemy2 import Geography

from app.core.database import Base
from app.core.config import settings


def get_spatial_type(geometry_type: str, srid: int = 4326):
    """Helper to return appropriate spatial type based on database"""
    if settings.database_url.startswith("sqlite"):
        return Text # Fallback to Text for SQLite without Spatialite
    return Geography(geometry_type=geometry_type, srid=srid)


class DisasterZone(Base):
    """Disaster zone model with polygon geometry for area definition"""
    
    __tablename__ = "disaster_zones"
    
    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True
    )
    
    # Zone information
    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True
    )
    
    # Regional Info
    kelurahan: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    kecamatan: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    kota: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    # Disaster classification
    disaster_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        index=True
    )  # 'flood', 'earthquake', 'landslide', 'fire', 'tsunami'
    
    risk_level: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1
    )  # 1-5 scale
    
    # Geospatial - Polygon area (PostGIS/Spatialite/Text Fallback)
    geometry = mapped_column(
        get_spatial_type("POLYGON", 4326),
        nullable=False
    )
    
    # Center point for quick reference
    center_point = mapped_column(
        get_spatial_type("POINT", 4326),
        nullable=True
    )
    
    # Standard coordinate fallback for SQLite/non-PostGIS
    lat: Mapped[Optional[float]] = mapped_column(nullable=True)
    lng: Mapped[Optional[float]] = mapped_column(nullable=True)
    
    # Impact radius in kilometers (set by petugas/admin)
    impact_radius_km: Mapped[Optional[float]] = mapped_column(
        nullable=True,
        default=5.0
    )  # default 5 km, valid range: 0.5 - 100 km
    
    # Sensor and real-time data
    sensor_data: Mapped[Optional[dict]] = mapped_column(
        JSON,
        default=dict,
        nullable=True
    )
    
    # AI prediction data
    ai_risk_score: Mapped[Optional[float]] = mapped_column(
        nullable=True
    )
    ai_last_updated: Mapped[Optional[datetime]] = mapped_column(
        DateTime,
        nullable=True
    )
    
    # Status
    is_active: Mapped[bool] = mapped_column(
        default=True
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

    # Relationship to River
    river_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("rivers.id", ondelete="SET NULL"),
        nullable=True
    )
    # Lazy load river to avoid circular import issues if not careful, 
    # but string reference "River" usually works if class is defined in same Base registry.
    river = relationship("River", backref="zones")
    
    # Constraints
    __table_args__ = (
        CheckConstraint(
            'risk_level >= 1 AND risk_level <= 5',
            name='ck_disaster_zones_risk_level'
        ),
        CheckConstraint(
            "disaster_type IN ('flood', 'earthquake', 'landslide', 'fire', 'tsunami', 'other')",
            name='ck_disaster_zones_disaster_type'
        ),
    )
    
    def __repr__(self):
        return f"<DisasterZone {self.name} ({self.disaster_type})>"
