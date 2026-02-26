from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.field_report import FieldReport
from app.services.ai_service import AIService
from app.services.region_service import RegionService
from app.schemas.field_report import FieldReportCreate, FieldReportResponse, FieldReportUpdate

router = APIRouter(prefix="/petugas", tags=["Petugas Lapangan"])

@router.post("/field-reports", response_model=FieldReportResponse)
async def create_field_report(
    data: FieldReportCreate,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Input data lapangan baru (khusus petugas/admin).
    """
    if user["role"] not in ["petugas", "admin"]:
        raise HTTPException(status_code=403, detail="Akses ditolak")

    # Validasi Region
    if data.province_id and data.regency_id and data.district_id and data.village_id:
        prov_name, city_name, dist_name, vill_name = await RegionService.validate_region_hierarchy(
            data.province_id, data.regency_id, data.district_id, data.village_id
        )
        data.kelurahan = vill_name
        data.kecamatan = dist_name
        data.kota = city_name
        data.location_name = f"{vill_name}, {dist_name}, {city_name}, {prov_name}"
    else:
        raise HTTPException(status_code=400, detail="Data wilayah harus lengkap")

    new_report = FieldReport(
        petugas_id=user["id"],
        zone_id=data.zone_id,
        province_id=data.province_id,
        regency_id=data.regency_id,
        district_id=data.district_id,
        village_id=data.village_id,
        location_name=data.location_name,
        kelurahan=data.kelurahan,
        kecamatan=data.kecamatan,
        kota=data.kota,
        lat=data.lat,
        lng=data.lng,
        disaster_type=data.disaster_type,
        severity=data.severity,
        water_level_cm=data.water_level_cm,
        affected_people=data.affected_people,
        road_accessible=data.road_accessible,
        needs_evacuation=data.needs_evacuation,
        description=data.description,
        photo_url=data.photo_url,
        status="active"
    )
    
    db.add(new_report)
    await db.commit()
    await db.refresh(new_report)
    
    # Trigger AI Processing
    await AIService.process_location_summary(db, data.location_name)
    
    # Return with petugas name enriched (hacky way, ideally use join or simpler response)
    response = FieldReportResponse.model_validate(new_report, from_attributes=True)
    # response.petugas_name = user["full_name"] # If schema supports it
    return response

@router.get("/field-reports", response_model=List[FieldReportResponse])
async def list_field_reports(
    location_name: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    disaster_type: Optional[str] = Query(None),
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if user["role"] not in ["petugas", "admin"]:
         raise HTTPException(status_code=403, detail="Akses ditolak")
         
    stmt = select(FieldReport).order_by(desc(FieldReport.created_at))
    
    if user["role"] == "petugas":
        stmt = stmt.where(FieldReport.petugas_id == user["id"])
        
    if location_name:
        stmt = stmt.where(FieldReport.location_name.ilike(f"%{location_name}%"))
    if status_filter:
        stmt = stmt.where(FieldReport.status == status_filter)
    if disaster_type:
         stmt = stmt.where(FieldReport.disaster_type == disaster_type)
         
    result = await db.execute(stmt)
    reports = result.scalars().all()
    return reports

@router.get("/field-reports/{report_id}", response_model=FieldReportResponse)
async def get_field_report(
    report_id: int,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(FieldReport).where(FieldReport.id == report_id)
    result = await db.execute(stmt)
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(status_code=404, detail="Laporan tidak ditemukan")
        
    if user["role"] == "petugas" and report.petugas_id != user["id"]:
         raise HTTPException(status_code=403, detail="Anda tidak memiliki akses")
         
    return report

@router.put("/field-reports/{report_id}", response_model=FieldReportResponse)
async def update_field_report(
    report_id: int,
    data: FieldReportUpdate,
    user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(FieldReport).where(FieldReport.id == report_id)
    result = await db.execute(stmt)
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(status_code=404, detail="Laporan tidak ditemukan")
        
    if user["role"] == "petugas" and report.petugas_id != user["id"]:
         raise HTTPException(status_code=403, detail="Anda tidak memiliki akses")
    
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(report, key, value)
        
    report.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(report)
    
    # Re-process AI Summary
    await AIService.process_location_summary(db, report.location_name)
    
    return report
