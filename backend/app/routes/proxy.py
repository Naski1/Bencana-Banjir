"""
Regional Data Proxy Routes
"""
from fastapi import APIRouter, Depends
from app.services.region_service import RegionService

router = APIRouter(prefix="/proxy", tags=["🗺️ Data Wilayah"])

@router.get("/provinces")
async def get_provinces():
    """Get all Indonesian provinces"""
    return await RegionService.get_all_provinces()

@router.get("/cities/{prov_id}")
async def get_cities(prov_id: str):
    """Get cities/regencies in a province"""
    return await RegionService.get_cities_by_province(prov_id)

@router.get("/districts/{city_id}")
async def get_districts(city_id: str):
    """Get districts in a city"""
    return await RegionService.get_districts_by_city(city_id)

@router.get("/villages/{dist_id}")
async def get_villages(dist_id: str):
    """Get villages in a district"""
    return await RegionService.get_villages_by_district(dist_id)
