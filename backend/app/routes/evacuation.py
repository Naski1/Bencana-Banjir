"""
Evacuation routes - Find optimal evacuation paths and shelters
"""
from datetime import datetime
from typing import List, Optional
from math import radians, sin, cos, sqrt, atan2

from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, Field

from app.core.security import get_current_user_id
from app.core.deps import get_current_user


from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.database import get_db
from app.models.shelter import Shelter as ShelterModel

router = APIRouter(prefix="/evacuation", tags=["Evacuation"])


class Coordinate(BaseModel):
    """GPS Coordinate"""
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)


class ShelterSchema(BaseModel):
    """Emergency shelter/refuge"""
    id: int
    name: str
    address: Optional[str] = None
    lat: float
    lng: float
    capacity: int
    current_occupancy: int
    type: str  # school, mosque, community_center, stadium
    facilities: List[str]
    contact: Optional[str] = None
    distance_km: Optional[float] = None
    is_open: bool = True


class ShelterCreate(BaseModel):
    """Schema for creating a new shelter"""
    name: str = Field(..., min_length=1, max_length=255)
    address: Optional[str] = None
    lat: float = Field(..., ge=-90, le=90)
    lng: float = Field(..., ge=-180, le=180)
    capacity: int = Field(..., ge=1)
    type: str = Field(..., description="school, mosque, community_center, stadium, other")
    facilities: List[str] = []
    contact: Optional[str] = None
    is_open: bool = True


class RouteStep(BaseModel):
    """Single step in evacuation route"""
    instruction: str
    distance_m: float
    duration_s: float
    coordinates: Coordinate


class EvacuationRoute(BaseModel):
    """Complete evacuation route"""
    from_location: Coordinate
    to_shelter: ShelterSchema
    total_distance_km: float
    estimated_time_min: float
    steps: List[RouteStep]
    warnings: List[str] = []
    alternative_routes: int = 0


# Sample shelters data (in production, this would come from database)
SAMPLE_SHELTERS = [
    {
        "id": 1,
        "name": "Gedung Balai Desa Cempaka",
        "address": "Jl. Cempaka No. 15, Kec. Cempaka",
        "lat": -6.2088,
        "lng": 106.8456,
        "capacity": 200,
        "current_occupancy": 45,
        "type": "community_center",
        "facilities": ["toilet", "dapur_umum", "p3k", "mushola"],
        "contact": "021-12345678",
        "is_open": True
    },
    {
        "id": 2,
        "name": "Masjid Agung Al-Hidayah",
        "address": "Jl. Masjid Raya No. 1",
        "lat": -6.2150,
        "lng": 106.8520,
        "capacity": 500,
        "current_occupancy": 120,
        "type": "mosque",
        "facilities": ["toilet", "mushola", "p3k", "air_bersih"],
        "contact": "021-87654321",
        "is_open": True
    },
    {
        "id": 3,
        "name": "SDN Melati 01",
        "address": "Jl. Pendidikan No. 8",
        "lat": -6.2020,
        "lng": 106.8400,
        "capacity": 300,
        "current_occupancy": 80,
        "type": "school",
        "facilities": ["toilet", "lapangan", "p3k", "dapur_umum"],
        "contact": "021-11112222",
        "is_open": True
    },
    {
        "id": 4,
        "name": "GOR Kecamatan",
        "address": "Jl. Olahraga No. 5",
        "lat": -6.1980,
        "lng": 106.8550,
        "capacity": 1000,
        "current_occupancy": 250,
        "type": "stadium",
        "facilities": ["toilet", "p3k", "dapur_umum", "posko_kesehatan", "mushola"],
        "contact": "021-33334444",
        "is_open": True
    }
]


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate distance between two points in kilometers"""
    R = 6371  # Earth's radius in kilometers
    
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    
    return R * c


@router.get("/shelters", response_model=List[ShelterSchema])
async def get_all_shelters(
    type: Optional[str] = Query(None, description="Shelter type filter"),
    open_only: bool = Query(True, description="Only show open shelters"),
    limit: int = Query(100, description="Max records to return"),
    skip: int = Query(0, description="Skip records for pagination"),
    db: AsyncSession = Depends(get_db)
):
    """
    Get all shelters with pagination.
    """
    stmt = select(ShelterModel)
    if type:
        stmt = stmt.where(ShelterModel.type == type)
    if open_only:
        stmt = stmt.where(ShelterModel.is_open == True)
        
    stmt = stmt.limit(limit).offset(skip).order_by(ShelterModel.id.desc())
        
    result = await db.execute(stmt)
    all_shelters = result.scalars().all()
    
    # Needs a complete transformation to dict because distance_km won't be calculated here
    # Since Distance is null, we can return as is and Pydantic will set it to None based on default
    shelters_list = []
    for s in all_shelters:
        s_dict = {c.name: getattr(s, c.name) for c in s.__table__.columns}
        shelters_list.append(ShelterSchema(**s_dict))
        
    return shelters_list


@router.get("/shelters/nearby", response_model=List[ShelterSchema])
async def get_nearby_shelters(
    lat: float = Query(..., ge=-90, le=90, description="Your latitude"),
    lng: float = Query(..., ge=-180, le=180, description="Your longitude"),
    radius: float = Query(10.0, ge=0.1, le=50, description="Radius in km"),
    type: Optional[str] = Query(None, description="Shelter type filter"),
    open_only: bool = Query(True, description="Only show open shelters"),
    db: AsyncSession = Depends(get_db)
):
    """
    Find nearby emergency shelters/evacuation points.
    """
    stmt = select(ShelterModel)
    if type:
        stmt = stmt.where(ShelterModel.type == type)
    if open_only:
        stmt = stmt.where(ShelterModel.is_open == True)
        
    result = await db.execute(stmt)
    all_shelters = result.scalars().all()
    
    nearby_shelters = []
    for s in all_shelters:
        dist = haversine_distance(lat, lng, s.lat, s.lng)
        if dist <= radius:
            # Convert to Pydantic schema
            s_dict = {c.name: getattr(s, c.name) for c in s.__table__.columns}
            s_dict['distance_km'] = round(dist, 2)
            nearby_shelters.append(ShelterSchema(**s_dict))
            
    # Sort by distance
    nearby_shelters.sort(key=lambda x: x.distance_km)
    
    return nearby_shelters


@router.post("/shelters", response_model=ShelterSchema, status_code=status.HTTP_201_CREATED)
async def create_shelter(
    data: ShelterCreate,
    user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Input data shelter baru (khusus petugas/admin).
    """
    if user.role not in ["petugas", "admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ditolak. Hanya admin dan petugas yang dapat membuat shelter."
        )

    new_shelter = ShelterModel(
        name=data.name,
        address=data.address,
        lat=data.lat,
        lng=data.lng,
        capacity=data.capacity,
        current_occupancy=0,
        type=data.type,
        facilities=data.facilities,
        contact=data.contact,
        is_open=data.is_open
    )
    
    db.add(new_shelter)
    await db.commit()
    await db.refresh(new_shelter)
    
    s_dict = {c.name: getattr(new_shelter, c.name) for c in new_shelter.__table__.columns}
    return ShelterSchema(**s_dict)


class ShelterUpdate(BaseModel):
    """Schema for updating an existing shelter"""
    name: Optional[str] = None
    address: Optional[str] = None
    lat: Optional[float] = Field(None, ge=-90, le=90)
    lng: Optional[float] = Field(None, ge=-180, le=180)
    capacity: Optional[int] = Field(None, ge=1)
    current_occupancy: Optional[int] = Field(None, ge=0)
    type: Optional[str] = None
    facilities: Optional[List[str]] = None
    contact: Optional[str] = None
    is_open: Optional[bool] = None


@router.put("/shelters/{shelter_id}", response_model=ShelterSchema)
async def update_shelter(
    shelter_id: int,
    data: ShelterUpdate,
    user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Update data shelter (khusus admin).
    """
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ditolak. Hanya admin yang dapat mengubah data shelter."
        )

    stmt = select(ShelterModel).where(ShelterModel.id == shelter_id)
    result = await db.execute(stmt)
    shelter = result.scalar_one_or_none()

    if not shelter:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shelter tidak ditemukan"
        )

    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(shelter, key, value)

    from datetime import datetime as dt
    shelter.updated_at = dt.utcnow()

    await db.commit()
    await db.refresh(shelter)

    s_dict = {c.name: getattr(shelter, c.name) for c in shelter.__table__.columns}
    return ShelterSchema(**s_dict)


@router.delete("/shelters/{shelter_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_shelter(
    shelter_id: int,
    user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Hapus shelter (khusus admin).
    """
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ditolak. Hanya admin yang dapat menghapus shelter."
        )

    stmt = select(ShelterModel).where(ShelterModel.id == shelter_id)
    result = await db.execute(stmt)
    shelter = result.scalar_one_or_none()

    if not shelter:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shelter tidak ditemukan"
        )

    await db.delete(shelter)
    await db.commit()
    return None


@router.get("/routes", response_model=EvacuationRoute)
async def get_evacuation_route(
    from_lat: float = Query(..., ge=-90, le=90, description="Starting latitude"),
    from_lng: float = Query(..., ge=-180, le=180, description="Starting longitude"),
    to_shelter_id: Optional[int] = Query(None, description="Specific shelter ID"),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db)
):
    """
    Get optimal evacuation route from current location to nearest/specified shelter.
    
    In production, this would integrate with:
    - Google Maps Directions API
    - OpenRouteService
    - Real-time traffic/flood data
    """
    # Find target shelter
    if to_shelter_id:
        stmt = select(ShelterModel).where(ShelterModel.id == to_shelter_id)
        result = await db.execute(stmt)
        shelter_data = result.scalar_one_or_none()
        
        if not shelter_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Shelter tidak ditemukan"
            )
    else:
        stmt = select(ShelterModel).where(ShelterModel.is_open == True)
        result = await db.execute(stmt)
        shelters = result.scalars().all()
        
        nearest = None
        min_distance = float('inf')
        
        for s in shelters:
            distance = haversine_distance(from_lat, from_lng, s.lat, s.lng)
            if distance < min_distance:
                min_distance = distance
                nearest = s
        
        if not nearest:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Tidak ada shelter tersedia"
            )
        
        shelter_data = nearest
    
    # Calculate distance
    distance = haversine_distance(
        from_lat, from_lng,
        shelter_data.lat, shelter_data.lng
    )
    
    # Estimate walking time (average 5 km/h)
    estimated_time = (distance / 5) * 60  # minutes
    
    # Generate simple route steps (in production, use routing API)
    steps = [
        RouteStep(
            instruction="Keluar dari lokasi saat ini dan menuju jalan utama",
            distance_m=100,
            duration_s=120,
            coordinates=Coordinate(lat=from_lat, lng=from_lng)
        ),
        RouteStep(
            instruction=f"Lanjutkan menuju {shelter_data.name}",
            distance_m=(distance * 1000) - 200,
            duration_s=(estimated_time * 60) - 240,
            coordinates=Coordinate(
                lat=(from_lat + shelter_data.lat) / 2,
                lng=(from_lng + shelter_data.lng) / 2
            )
        ),
        RouteStep(
            instruction=f"Anda telah tiba di {shelter_data.name}",
            distance_m=100,
            duration_s=120,
            coordinates=Coordinate(lat=shelter_data.lat, lng=shelter_data.lng)
        )
    ]
    
    # Check for warnings
    warnings = []
    if distance > 5:
        warnings.append("Jarak cukup jauh, pertimbangkan menggunakan kendaraan")
    if shelter_data.current_occupancy > shelter_data.capacity * 0.8:
        warnings.append("Shelter hampir penuh, siapkan alternatif")
    
    # Convert manually to schema
    s_dict = {c.name: getattr(shelter_data, c.name) for c in shelter_data.__table__.columns}
    s_dict['distance_km'] = round(distance, 2)
    shelter = ShelterSchema(**s_dict)
    
    return EvacuationRoute(
        from_location=Coordinate(lat=from_lat, lng=from_lng),
        to_shelter=shelter,
        total_distance_km=round(distance, 2),
        estimated_time_min=round(estimated_time, 1),
        steps=steps,
        warnings=warnings,
        alternative_routes=len([s for s in SAMPLE_SHELTERS if s["is_open"]]) - 1
    )


@router.get("/shelters/{shelter_id}", response_model=ShelterSchema)
async def get_shelter_details(
    shelter_id: int,
    lat: Optional[float] = Query(None, ge=-90, le=90),
    lng: Optional[float] = Query(None, ge=-180, le=180),
    db: AsyncSession = Depends(get_db)
):
    """
    Get detailed information about a specific shelter.
    """
    stmt = select(ShelterModel).where(ShelterModel.id == shelter_id)
    result = await db.execute(stmt)
    shelter_data = result.scalar_one_or_none()
    
    if not shelter_data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shelter tidak ditemukan"
        )
    
    distance = None
    if lat is not None and lng is not None:
        distance = round(haversine_distance(lat, lng, shelter_data.lat, shelter_data.lng), 2)
    
    s_dict = {c.name: getattr(shelter_data, c.name) for c in shelter_data.__table__.columns}
    s_dict['distance_km'] = distance
    return ShelterSchema(**s_dict)
