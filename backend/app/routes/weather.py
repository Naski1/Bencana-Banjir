from typing import Optional
from fastapi import APIRouter, HTTPException
from app.services.bmkg_service import fetch_weather_forecast

router = APIRouter(prefix="/weather", tags=["Cuaca (BMKG)"])

@router.get("/forecast")
async def get_weather_forecast(
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    adm4: Optional[str] = None,
):
    """
    Get weather forecast for a specific region.
    Default is Paiton, Probolinggo.
    """
    data = await fetch_weather_forecast(adm4_code=adm4, lat=lat, lng=lng)
    if not data:
        raise HTTPException(status_code=503, detail="Data cuaca tidak tersedia")
    return data
