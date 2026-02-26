"""
Reports routes - Crowdsourced disaster reports
"""
from datetime import datetime
from typing import List, Optional
import os
import uuid

from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from geoalchemy2.functions import ST_DWithin, ST_Distance

from app.core.database import get_db
from app.core.security import get_current_user_id
from app.core.deps import get_current_user
from app.core.config import settings
from app.models.report import Report
from app.schemas.report import (
    ReportCreate,
    ReportResponse,
    ReportNearbyQuery,
    ReportNearbyResponse,
    ReportAnalysis,
    ReportPhotoUpload
)
from app.services.region_service import RegionService
from app.services.ai_service import AIService


router = APIRouter(prefix="/reports", tags=["Reports"])


@router.post("/", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
async def create_report(
    report_data: ReportCreate,
    user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new disaster report with regional mapping.
    """
    # 1. Validate & Enrich Region
    prov_name, city_name, dist_name, vill_name = await RegionService.validate_region_hierarchy(
        report_data.province_id, report_data.regency_id, report_data.district_id, report_data.village_id
    )
    
    # 2. Prepare location point if provided
    point = None
    if report_data.longitude is not None and report_data.latitude is not None:
        point_str = f"SRID=4326;POINT({report_data.longitude} {report_data.latitude})"
        point = func.ST_GeogFromText(point_str)
    
    # 3. Create Report
    new_report = Report(
        user_id=user.id,
        type=report_data.type.value,
        title=report_data.title,
        description=report_data.description,
        location=point,
        latitude=report_data.latitude,
        longitude=report_data.longitude,
        province_id=report_data.province_id,
        regency_id=report_data.regency_id,
        district_id=report_data.district_id,
        village_id=report_data.village_id,
        location_name=report_data.location_name or vill_name,
        kelurahan=vill_name,
        kecamatan=dist_name,
        kota=city_name,
        address=report_data.address or f"{vill_name}, {dist_name}, {city_name}, {prov_name}",
        zone_id=report_data.zone_id,
        # AI dummy results (simulating AI pre-analysis)
        ai_damage_analysis={
             "water_level_cm": report_data.water_level_cm,
             "affected_people": report_data.affected_people,
             "road_accessible": report_data.road_accessible,
             "needs_evacuation": report_data.needs_evacuation,
             "damage_level": "moderate"
        }
    )
    
    db.add(new_report)
    await db.commit()
    await db.refresh(new_report)
    
    # 4. Trigger AI Summary processing for this location
    await AIService.process_location_summary(db, new_report.location_name)
    
    return new_report


@router.post("/{report_id}/upload-photo", response_model=ReportPhotoUpload)
async def upload_report_photo(
    report_id: int,
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db)
):
    """
    Upload a photo for a disaster report.
    
    Supported formats: JPG, JPEG, PNG
    Maximum size: 10MB
    
    After upload, the image will be queued for AI analysis.
    """
    # Get report
    result = await db.execute(
        select(Report).where(
            Report.id == report_id,
            Report.user_id == user_id
        )
    )
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Laporan tidak ditemukan atau bukan milik Anda"
        )
    
    # Validate file
    if file.content_type not in ["image/jpeg", "image/jpg", "image/png"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Format file tidak didukung. Gunakan JPG atau PNG"
        )
    
    # Generate unique filename
    file_ext = file.filename.split(".")[-1]
    filename = f"{uuid.uuid4().hex}.{file_ext}"
    file_path = os.path.join(settings.upload_dir, "reports", filename)
    
    # Ensure directory exists
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    
    # Save file
    content = await file.read()
    if len(content) > settings.max_upload_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ukuran file terlalu besar (max 10MB)"
        )
    
    with open(file_path, "wb") as f:
        f.write(content)
    
    # Update report with photo URL
    photo_url = f"/uploads/reports/{filename}"
    current_photos = report.photo_urls or []
    current_photos.append(photo_url)
    report.photo_urls = current_photos
    report.updated_at = datetime.utcnow()
    
    await db.commit()
    
    # TODO: Queue AI analysis task
    # await queue_ai_analysis(report_id, file_path)
    
    return ReportPhotoUpload(
        photo_url=photo_url,
        upload_time=datetime.utcnow()
    )


@router.get("/nearby", response_model=List[ReportNearbyResponse])
async def get_nearby_reports(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    radius: float = Query(5.0, ge=0.1, le=50),
    type: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db)
):
    """
    Get disaster reports near a location.
    
    - **lat**: Latitude
    - **lng**: Longitude
    - **radius**: Radius in kilometers (default 5km)
    """
    is_sqlite = settings.database_url.startswith("sqlite")
    
    if is_sqlite:
        # Bounding box fallback for SQLite (approximate 1 deg lat = 111km)
        lat_delta = radius / 111.0
        lng_delta = radius / 100.0 # Approximation
        
        query = select(Report).where(
            Report.latitude >= lat - lat_delta,
            Report.latitude <= lat + lat_delta,
            Report.longitude >= lng - lng_delta,
            Report.longitude <= lng + lng_delta
        )
        # Add a dummy distance_km for SQLite
        query = query.add_columns(func.abs(Report.latitude - lat).label("distance_km"))
    else:
        radius_meters = radius * 1000
        point = f"SRID=4326;POINT({lng} {lat})"
        
        query = select(
            Report,
            (ST_Distance(
                Report.location,
                func.ST_GeogFromText(point)
            ) / 1000).label("distance_km")
        ).where(
            ST_DWithin(
                Report.location,
                func.ST_GeogFromText(point),
                radius_meters
            )
        )
    
    if type:
        query = query.where(Report.type == type)
    if status:
        query = query.where(Report.status == status)
    
    if not is_sqlite:
        query = query.order_by("distance_km")
    
    query = query.limit(limit)
    
    result = await db.execute(query)
    rows = result.all()
    
    reports = []
    for report, distance_km in rows:
        reports.append(ReportNearbyResponse(
            id=report.id,
            user_id=str(report.user_id),
            type=report.type,
            title=report.title,
            description=report.description,
            address=report.address,
            photo_urls=report.photo_urls or [],
            status=report.status,
            priority=report.priority,
            ai_analyzed=report.ai_analyzed,
            ai_damage_analysis=report.ai_damage_analysis,
            zone_id=report.zone_id,
            response_status=report.response_status,
            responded_at=report.responded_at,
            created_at=report.created_at,
            updated_at=report.updated_at,
            distance_km=round(distance_km, 2)
        ))
    
    return reports


@router.get("/{report_id}", response_model=ReportResponse)
async def get_report(
    report_id: int,
    db: AsyncSession = Depends(get_db)
):
    """
    Get a specific report by ID.
    """
    result = await db.execute(
        select(Report).where(Report.id == report_id)
    )
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Laporan tidak ditemukan"
        )
    
    return ReportResponse(
        id=report.id,
        user_id=str(report.user_id),
        type=report.type,
        title=report.title,
        description=report.description,
        address=report.address,
        photo_urls=report.photo_urls or [],
        status=report.status,
        priority=report.priority,
        ai_analyzed=report.ai_analyzed,
        ai_damage_analysis=report.ai_damage_analysis,
        zone_id=report.zone_id,
        response_status=report.response_status,
        responded_at=report.responded_at,
        created_at=report.created_at,
        updated_at=report.updated_at
    )


@router.get("/{report_id}/analysis", response_model=ReportAnalysis)
async def get_report_analysis(
    report_id: int,
    db: AsyncSession = Depends(get_db)
):
    """
    Get AI damage analysis results for a report.
    
    Returns analysis only if AI processing is complete.
    """
    result = await db.execute(
        select(Report).where(Report.id == report_id)
    )
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Laporan tidak ditemukan"
        )
    
    if not report.ai_analyzed or not report.ai_damage_analysis:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Analisis AI belum tersedia"
        )
    
    analysis = report.ai_damage_analysis
    return ReportAnalysis(
        damage_level=analysis.get("damage_level", "unknown"),
        confidence=analysis.get("confidence", 0.0),
        detected_objects=analysis.get("detected_objects", []),
        priority_score=analysis.get("priority_score", 5),
        estimated_affected=analysis.get("estimated_affected"),
        recommendations=analysis.get("recommendations", []),
        analyzed_at=datetime.fromisoformat(analysis.get("analyzed_at", datetime.utcnow().isoformat()))
    )
