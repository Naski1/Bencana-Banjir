import uuid
from datetime import datetime
from typing import Optional
from sqlalchemy import String, Integer, Float, Text, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base, GUID

class FieldReport(Base):
    """
    Laporan dari Petugas Lapangan (Field Officer).
    """
    __tablename__ = "field_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    petugas_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("users.id"), nullable=False)
    zone_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    
    # Regional IDs
    province_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    regency_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    district_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    village_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    
    # Location Names
    location_name: Mapped[str] = mapped_column(String, nullable=False)
    kelurahan: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    kecamatan: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    kota: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    
    # Coordinates
    lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lng: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    
    # Disaster Details
    disaster_type: Mapped[str] = mapped_column(String, nullable=False)
    severity: Mapped[str] = mapped_column(String, default="moderate")
    water_level_cm: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    affected_people: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    road_accessible: Mapped[bool] = mapped_column(Boolean, default=True)
    needs_evacuation: Mapped[bool] = mapped_column(Boolean, default=False)
    impact_radius_km: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=None)  # km, 0.5-100
    
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    photo_url: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, default="active")
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
