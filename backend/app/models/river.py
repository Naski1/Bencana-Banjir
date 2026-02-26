"""
River model for flood monitoring and risk analysis
"""
from typing import Optional, List
from sqlalchemy import String, Integer, Float, Text, JSON, Enum
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
import enum

class RiverStatus(str, enum.Enum):
    NORMAL = "normal"
    WASPADA = "waspada"  # Alert Level 1
    SIAGA = "siaga"      # Alert Level 2
    AWAS = "awas"        # Alert Level 3 (Danger)

class River(Base):
    __tablename__ = "rivers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    
    # Path coordinates: [[lat, lng], [lat, lng], ...]
    path_coordinates: Mapped[List[List[float]]] = mapped_column(JSON, nullable=False)
    
    # Current Status
    status: Mapped[str] = mapped_column(
        String(20), 
        default=RiverStatus.NORMAL.value,
        nullable=False
    )
    
    current_level: Mapped[float] = mapped_column(Float, default=0.0) # In meters
    
    # Thresholds for status changes (in meters)
    # Example: {"waspada": 1.5, "siaga": 2.5, "awas": 4.0}
    thresholds: Mapped[dict] = mapped_column(JSON, default=dict)
    
    # Recommended Actions per status
    # Example: {"normal": "Monitor berkala", "waspada": "Siapkan tim evakuasi", ...}
    recommended_actions: Mapped[dict] = mapped_column(JSON, default=dict)
    
    # List of Zone IDs or Names linked to this river
    # When river floods, these zones might be auto-alerted
    affected_zones: Mapped[Optional[List[str]]] = mapped_column(JSON, default=list)
    
    def __repr__(self):
        return f"<River {self.name} - {self.status}>"
