from fastapi import APIRouter, HTTPException
from app.services.bmkg_service import fetch_weather_forecast

router = APIRouter(prefix="/weather", tags=["Cuaca (BMKG)"])

@router.get("/forecast")
async def get_weather_forecast(
    # Default to Paiton, Probolinggo (35.13.12.2001 - Karanganyar or similar generic Paiton code)
    # Using 35.13.12 for Kecamatan Paiton
    adm4: str = "35.13.12.2001",
):
    """
    Get weather forecast for a specific region.
    Default is Paiton, Probolinggo.
    """
    data = await fetch_weather_forecast(adm4)
    if not data:
        raise HTTPException(status_code=503, detail="Data cuaca tidak tersedia")
    return data
