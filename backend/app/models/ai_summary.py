"""
AI Summary model for pre-processed disaster location conclusions
"""
from datetime import datetime
from typing import Optional, List

from sqlalchemy import String, Integer, Text, DateTime, JSON, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AISummary(Base):
    """
    AI-generated summary for a specific location based on aggregated field reports
    """
    
    __tablename__ = "ai_summaries"
    
    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True
    )
    
    location_name: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
        index=True
    )
    
    zone_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("disaster_zones.id", ondelete="SET NULL"),
        nullable=True
    )
    
    kelurahan: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    kecamatan: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    kota: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    
    summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    
    risk_level: Mapped[int] = mapped_column(Integer, default=1)
    
    current_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    
    key_findings: Mapped[Optional[List[str]]] = mapped_column(
        JSON,
        default=list,
        nullable=True
    )
    
    recommendations: Mapped[Optional[List[str]]] = mapped_column(
        JSON,
        default=list,
        nullable=True
    )
    
    total_reports: Mapped[int] = mapped_column(Integer, default=0)
    
    last_report_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime,
        nullable=True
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
        return f"<AISummary {self.location_name} - Level {self.risk_level}>"
