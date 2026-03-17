"""
User schemas for request/response validation
"""
from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel, Field, EmailStr, field_validator
import re


class EmergencyContact(BaseModel):
    """Emergency contact information"""
    name: str = Field(..., min_length=1, max_length=255)
    phone: str = Field(..., min_length=10, max_length=20)
    relationship: Optional[str] = Field(None, max_length=100)


class UserBase(BaseModel):
    """Base user schema"""
    phone: str = Field(..., min_length=10, max_length=20)
    
    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v):
        # Indonesian phone format: +62xxx or 08xxx
        pattern = r'^(\+62|62|0)[0-9]{9,13}$'
        if not re.match(pattern, v.replace(" ", "").replace("-", "")):
            raise ValueError("Format nomor telepon tidak valid")
        return v.replace(" ", "").replace("-", "")


class UserCreate(UserBase):
    """Schema for user registration"""
    password: str = Field(..., min_length=8, max_length=100)
    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(None, max_length=255)
    
    # Regional IDs (Required for new registration)
    province_id: str
    regency_id: str
    district_id: str
    village_id: str
    
    emergency_contact: Optional[EmergencyContact] = None
    device_token: Optional[str] = None
    
    @field_validator("password")
    @classmethod
    def validate_password(cls, v):
        if len(v) < 8:
            raise ValueError("Password minimal 8 karakter")
        return v



class UserCreateAdmin(UserCreate):
    """Schema for admin user creation (allows role setting)"""
    role: str = Field("user", pattern="^(user|petugas|admin)$")


class UserLogin(BaseModel):
    """Schema for user login"""
    phone: str = Field(..., min_length=10, max_length=20)
    password: str = Field(..., min_length=1)


class UserUpdate(BaseModel):
    """Schema for updating user profile or role (admin-only)"""
    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(None, max_length=255)
    role: Optional[str] = Field(None, pattern="^(user|petugas|admin)$")
    assigned_zone_id: Optional[int] = None
    assigned_shelter_id: Optional[int] = None
    
    # Optional Regional update
    province_id: Optional[str] = None
    regency_id: Optional[str] = None
    district_id: Optional[str] = None
    village_id: Optional[str] = None
    
    emergency_contact: Optional[EmergencyContact] = None
    device_token: Optional[str] = None


class UserAdminUpdate(BaseModel):
    """Schema for admin updating any user profile"""
    phone: Optional[str] = Field(None, min_length=10, max_length=20)
    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(None, max_length=255)
    role: Optional[str] = Field(None, pattern="^(user|petugas|admin)$")
    password: Optional[str] = Field(None, min_length=8)
    is_active: Optional[bool] = None
    assigned_zone_id: Optional[int] = None
    assigned_shelter_id: Optional[int] = None
    
    # Optional Regional update
    province_id: Optional[str] = None
    regency_id: Optional[str] = None
    district_id: Optional[str] = None
    village_id: Optional[str] = None
    
    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v):
        if v is None: return v
        # Indonesian phone format: +62xxx or 08xxx
        pattern = r'^(\+62|62|0)[0-9]{9,13}$'
        if not re.match(pattern, v.replace(" ", "").replace("-", "")):
            raise ValueError("Format nomor telepon tidak valid")
        return v.replace(" ", "").replace("-", "")

    @field_validator("password")
    @classmethod
    def validate_password(cls, v):
        if v is None: return v
        if len(v) < 8:
            raise ValueError("Password minimal 8 karakter")
        return v


class UserLocationUpdate(BaseModel):
    """Schema for updating user location"""
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class UserResponse(BaseModel):
    """Schema for user response"""
    id: Any  # Can be UUID or int depending on DB
    phone: str
    email: Optional[str] = None
    full_name: Optional[str] = None
    role: str
    
    # Regional Info
    province_name: Optional[str] = None
    regency_name: Optional[str] = None
    district_name: Optional[str] = None
    village_name: Optional[str] = None
    full_address: Optional[str] = None
    
    assigned_zone_id: Optional[int] = None
    assigned_shelter_id: Optional[int] = None
    is_active: bool
    emergency_contact: Optional[Dict[str, Any]] = None
    created_at: datetime
    
    class Config:
        from_attributes = True


class UserLocationResponse(BaseModel):
    """Schema for user location response"""
    latitude: float
    longitude: float
    updated_at: Optional[datetime] = None
