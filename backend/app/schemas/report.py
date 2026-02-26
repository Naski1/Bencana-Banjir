"""
Report schemas for crowdsourced disaster reports
"""
from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field
from enum import Enum


class ReportTypeEnum(str, Enum):
    FLOOD = "flood"
    FIRE = "fire"
    LANDSLIDE = "landslide"
    EARTHQUAKE_DAMAGE = "earthquake_damage"
    ROAD_BLOCKED = "road_blocked"
    EVACUATION_NEEDED = "evacuation_needed"
    MISSING_PERSON = "missing_person"
    OTHER = "other"


class ReportStatusEnum(str, Enum):
    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"
    RESOLVED = "resolved"


class ReportBase(BaseModel):
    """Base report schema"""
    type: ReportTypeEnum
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None


class ReportCreate(ReportBase):
    """Schema for creating a report"""
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    
    # Regional IDs (Required for consistency with test_server)
    province_id: str
    regency_id: str
    district_id: str
    village_id: str
    
    location_name: Optional[str] = None
    address: Optional[str] = None
    
    # Petugas specific fields
    zone_id: Optional[int] = None
    water_level_cm: Optional[int] = None
    affected_people: Optional[int] = None
    road_accessible: bool = True
    needs_evacuation: bool = False


class ReportUpdate(BaseModel):
    """Schema for updating a report"""
    title: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    status: Optional[ReportStatusEnum] = None
    priority: Optional[int] = Field(None, ge=1, le=10)


class ReportPhotoUpload(BaseModel):
    """Response after photo upload"""
    photo_url: str
    upload_time: datetime


class ReportAnalysis(BaseModel):
    """AI analysis result for a report"""
    damage_level: str  # none, minor, moderate, severe, catastrophic
    confidence: float = Field(..., ge=0, le=1)
    detected_objects: List[str] = []
    priority_score: int = Field(..., ge=1, le=10)
    estimated_affected: Optional[int] = None
    recommendations: List[str] = []
    analyzed_at: datetime


class ReportResponse(BaseModel):
    """Schema for report response"""
    id: int
    user_id: Any  # UUID or int
    type: str
    title: str
    description: Optional[str] = None
    
    # Regional names
    location_name: Optional[str] = None
    kelurahan: Optional[str] = None
    kecamatan: Optional[str] = None
    kota: Optional[str] = None
    address: Optional[str] = None
    
    photo_urls: List[str] = []
    status: str
    priority: int
    ai_analyzed: bool
    ai_damage_analysis: Optional[Dict[str, Any]] = None
    zone_id: Optional[int] = None
    response_status: Optional[str] = None
    responded_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    
    # Location as separate fields for easy access
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    
    class Config:
        from_attributes = True


class AISummaryResponse(BaseModel):
    """Schema for AI Summary response"""
    id: int
    location_name: str
    zone_id: Optional[int] = None
    kelurahan: Optional[str] = None
    kecamatan: Optional[str] = None
    kota: Optional[str] = None
    summary_text: str
    risk_level: int
    current_status: Optional[str] = None
    key_findings: List[str] = []
    recommendations: List[str] = []
    total_reports: int
    last_report_at: Optional[datetime] = None
    updated_at: datetime

    class Config:
        from_attributes = True


class ReportNearbyQuery(BaseModel):
    """Query for nearby reports"""
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    radius_km: float = Field(default=5.0, ge=0.1, le=50)
    type: Optional[ReportTypeEnum] = None
    status: Optional[ReportStatusEnum] = None
    limit: int = Field(default=20, ge=1, le=100)


class ReportNearbyResponse(ReportResponse):
    """Report with distance"""
    distance_km: float
