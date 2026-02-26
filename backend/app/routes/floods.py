from fastapi import APIRouter, HTTPException
from app.services.petabencana_service import (
    fetch_flood_data,
    fetch_recent_reports
)

router = APIRouter(prefix="/floods", tags=["Banjir (PetaBencana.id)"])

@router.get("/status")
async def get_flood_status(
    province: str = "jkt"
):
    """
    Get real-time flood status from PetaBencana.id.
    Default region: Jakarta (jkt).
    """
    data = await fetch_flood_data(province)
    return data

@router.get("/reports")
async def get_flood_reports(
     province: str = "jkt"
):
    """
    Get verified flood reports from PetaBencana.id.
    """
    data = await fetch_recent_reports(province)
    return data
