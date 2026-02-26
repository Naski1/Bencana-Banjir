from typing import List, Optional, Dict
from pydantic import BaseModel
from enum import Enum

class RiverStatus(str, Enum):
    NORMAL = "normal"
    WASPADA = "waspada"
    SIAGA = "siaga"
    AWAS = "awas"

class RiverBase(BaseModel):
    name: str
    description: Optional[str] = None
    path_coordinates: List[List[float]]
    thresholds: Dict[str, float] = {}
    recommended_actions: Dict[str, str] = {}
    affected_zones: Optional[List[str]] = []

class RiverCreate(RiverBase):
    pass

class RiverUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    path_coordinates: Optional[List[List[float]]] = None
    status: Optional[RiverStatus] = None
    current_level: Optional[float] = None
    thresholds: Optional[Dict[str, float]] = None
    recommended_actions: Optional[Dict[str, str]] = None
    affected_zones: Optional[List[str]] = None

class RiverResponse(RiverBase):
    id: int
    status: RiverStatus
    current_level: float

    class Config:
        from_attributes = True
