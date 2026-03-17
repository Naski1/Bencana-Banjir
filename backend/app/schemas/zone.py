"""
Zone schemas for disaster zone API
"""
from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field


class ZoneBase(BaseModel):
    """Base zone schema"""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    disaster_type: str = Field(..., pattern="^(flood|earthquake|landslide|fire|tsunami|other)$")
    risk_level: int = Field(..., ge=1, le=5)


class ZoneCreate(ZoneBase):
    """Schema for creating a disaster zone"""
    name: Optional[str] = Field(None, max_length=255) # Optional if auto-generated
    
    # GeoJSON Polygon coordinates (Optional if auto-generated from user location)
    geometry: Optional[Dict[str, Any]] = Field(
        None,
        description="GeoJSON Polygon geometry"
    )
    """
    Example:
    {
        "type": "Polygon",
        "coordinates": [[[lng1, lat1], [lng2, lat2], [lng3, lat3], [lng1, lat1]]]
    }
    """
    
    # Lat/Lng override for simple points (e.g. form auto-detection)
    center_lat: Optional[float] = None
    center_lng: Optional[float] = None
    sensor_data: Optional[Dict[str, Any]] = None
    impact_radius_km: Optional[float] = Field(5.0, ge=0.5, le=100, description="Radius dampak dalam km")


class ZoneUpdate(BaseModel):
    """Schema for updating a zone"""
    name: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    risk_level: Optional[int] = Field(None, ge=1, le=5)
    sensor_data: Optional[Dict[str, Any]] = None
    is_active: Optional[bool] = None
    impact_radius_km: Optional[float] = Field(None, ge=0.5, le=100, description="Radius dampak dalam km")


class ZoneResponse(BaseModel):
    """Schema for zone response"""
    id: int
    name: str
    description: Optional[str] = None
    disaster_type: str
    risk_level: int
    is_active: bool
    sensor_data: Optional[Dict[str, Any]] = None
    ai_risk_score: Optional[float] = None
    ai_last_updated: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    river_id: Optional[int] = None
    impact_radius_km: Optional[float] = 5.0
    
    class Config:
        from_attributes = True


class ZoneNearby(BaseModel):
    """Schema for nearby zones query"""
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    radius_km: float = Field(default=10.0, ge=0.1, le=100)


class ZoneNearbyResponse(ZoneResponse):
    """Zone response with distance"""
    distance_km: float
    center_lat: Optional[float] = None
    center_lng: Optional[float] = None
    impact_radius_km: Optional[float] = 5.0


class RiskAssessment(BaseModel):
    """AI risk assessment response"""
    zone_id: int
    zone_name: str
    disaster_type: str
    current_risk_level: int
    ai_risk_score: float = Field(..., ge=0, le=1)
    confidence: float = Field(..., ge=0, le=1)
    factors: List[Dict[str, Any]] = []
    recommendation: str
    last_updated: datetime
    
    class Config:
        from_attributes = True


class ZoneSensorUpdate(BaseModel):
    """Schema for updating zone sensor data"""
    sensor_data: Dict[str, Any] = Field(...)
    """
    Example:
    {
        "water_level": 150,  # cm
        "rainfall": 50,      # mm/hour
        "humidity": 85,      # percentage
        "temperature": 28,   # celsius
        "timestamp": "2024-01-01T00:00:00Z"
    }
    """
