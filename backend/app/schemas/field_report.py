from datetime import datetime
from typing import Optional, List
from uuid import UUID
from pydantic import BaseModel, Field

class FieldReportCreate(BaseModel):  # region IDs are optional, backend handles fallback
    # Location name is auto-generated from regions, but can be passed/overridden if needed logic allows
    location_name: Optional[str] = None 
    province_id: Optional[str] = Field(default=None)
    regency_id: Optional[str] = Field(default=None)
    district_id: Optional[str] = Field(default=None)
    village_id: Optional[str] = Field(default=None)
    zone_id: Optional[int] = None
    
    # Auto-filled by logic but defining here for completeness if passed manually (though logic overrides)
    kelurahan: Optional[str] = None
    kecamatan: Optional[str] = None
    kota: Optional[str] = None
    
    lat: Optional[float] = None
    lng: Optional[float] = None
    
    disaster_type: str = Field(..., pattern="^(flood|landslide|earthquake|fire|tsunami|other)$")
    severity: str = Field(default="moderate", pattern="^(minor|moderate|severe|extreme)$")
    water_level_cm: Optional[int] = None
    affected_people: Optional[int] = None
    road_accessible: bool = True
    needs_evacuation: bool = False
    
    description: Optional[str] = None
    photo_url: Optional[str] = None
    impact_radius_km: Optional[float] = Field(None, ge=0.5, le=100, description="Radius dampak dalam km")


class FieldReportUpdate(BaseModel):
    severity: Optional[str] = Field(None, pattern="^(minor|moderate|severe|extreme)$")
    water_level_cm: Optional[int] = None
    affected_people: Optional[int] = None
    road_accessible: Optional[bool] = None
    needs_evacuation: Optional[bool] = None
    description: Optional[str] = None
    status: Optional[str] = Field(None, pattern="^(active|resolved|outdated)$")
    impact_radius_km: Optional[float] = Field(None, ge=0.5, le=100, description="Radius dampak dalam km")


class FieldReportResponse(BaseModel):
    id: int
    petugas_id: UUID
    petugas_name: Optional[str] = None
    zone_id: Optional[int] = None
    
    location_name: str
    kelurahan: Optional[str] = None
    kecamatan: Optional[str] = None
    kota: Optional[str] = None
    
    lat: Optional[float] = None
    lng: Optional[float] = None
    
    disaster_type: str
    severity: str
    water_level_cm: Optional[int] = None
    affected_people: Optional[int] = None
    road_accessible: bool
    needs_evacuation: bool
    
    description: Optional[str] = None
    photo_url: Optional[str] = None
    status: str
    impact_radius_km: Optional[float] = None
    
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
