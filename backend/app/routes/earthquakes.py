from fastapi import APIRouter, HTTPException, Query
from typing import List, Optional
from app.services.bmkg_service import (
    fetch_latest_earthquake,
    fetch_recent_earthquakes,
    fetch_felt_earthquakes
)

router = APIRouter(prefix="/earthquakes", tags=["Gempa Bumi (BMKG)"])

@router.get("/latest")
async def get_latest_earthquake():
    """
    Get the latest major earthquake data from BMKG.
    """
    data = await fetch_latest_earthquake()
    if not data:
        raise HTTPException(status_code=503, detail="Data gempa tidak tersedia saat ini")
    return data

@router.get("/recent")
async def get_recent_earthquakes():
    """
    Get list of recent earthquakes (M > 5.0).
    """
    data = await fetch_recent_earthquakes()
    return data

@router.get("/felt")
async def get_felt_earthquakes():
    """
    Get list of earthquakes felt by people.
    """
    data = await fetch_felt_earthquakes()
    return data
