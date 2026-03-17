from datetime import datetime
from typing import Optional, List
from sqlalchemy import String, Integer, Float, Text, DateTime, JSON, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base

class Shelter(Base):
    """
    Posko Evakuasi / Shelter Model
    """
    __tablename__ = "shelters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    
    capacity: Mapped[int] = mapped_column(Integer, default=100)
    current_occupancy: Mapped[int] = mapped_column(Integer, default=0)
    
    type: Mapped[str] = mapped_column(String, default="community_center") 
    # school, mosque, stadium, government_office, community_center
    
    facilities: Mapped[List[str]] = mapped_column(JSON, default=list)
    contact: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=True)
