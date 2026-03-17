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
import inspect
from pydantic import BaseModel, Field

@router.get("/debug-schema")
def debug_schema():
    return {
        "file": inspect.getfile(FieldReportCreate),
        "required": list(FieldReportCreate.model_fields.keys()) if hasattr(FieldReportCreate, "model_fields") else list(FieldReportCreate.__fields__.keys()),
        "schema_required": FieldReportCreate.model_json_schema().get("required", []) if hasattr(FieldReportCreate, "model_json_schema") else FieldReportCreate.schema().get("required", [])
    }

@router.post("/field-reports", response_model=FieldReportResponse)
async def create_field_report(
    data: FieldReportCreate,
    user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Input data lapangan baru (khusus petugas/admin).
    """
    if user.role not in ["petugas", "admin"]:
        raise HTTPException(status_code=403, detail="Akses ditolak")

    # Validasi Region - use external API, fallback to reverse geocoding, then user profile
    if data.province_id and data.regency_id and data.district_id and data.village_id:
        try:
            prov_name, city_name, dist_name, vill_name = await RegionService.validate_region_hierarchy(
                data.province_id, data.regency_id, data.district_id, data.village_id
            )
            data.kelurahan = vill_name
            data.kecamatan = dist_name
            data.kota = city_name
            data.location_name = f"{vill_name}, {dist_name}, {city_name}, {prov_name}"
        except Exception:
            # Fallback to user's profile region data
            data.kelurahan = data.kelurahan or user.village_name or "Unknown"
            data.kecamatan = data.kecamatan or user.district_name or "Unknown"
            data.kota = data.kota or user.regency_name or "Unknown"
            data.location_name = data.location_name or f"{data.kelurahan}, {data.kecamatan}, {data.kota}"
    elif data.lat and data.lng:
        # Reverse geocode from GPS coordinates
        from app.services.geocode_service import reverse_geocode
        geo = await reverse_geocode(data.lat, data.lng)
        if geo and geo.get("village"):
            data.kelurahan = geo["village"]
            data.kecamatan = geo["district"]
            data.kota = geo["city"]
            prov = geo.get("province", "")
            # Build location_name from non-empty parts only
            parts = [p for p in [geo["village"], geo["district"], geo["city"], prov] if p]
            data.location_name = ", ".join(parts)
        else:
            # Reverse geocode failed — fallback to user profile
            data.kelurahan = user.village_name or "Unknown"
            data.kecamatan = user.district_name or "Unknown"
            data.kota = user.regency_name or "Unknown"
            data.location_name = f"{data.kelurahan}, {data.kecamatan}, {data.kota}"
    else:
        # No coordinates and no region IDs — use user's profile
        data.province_id = data.province_id or user.province_id
        data.regency_id = data.regency_id or user.regency_id
        data.district_id = data.district_id or user.district_id
        data.village_id = data.village_id or user.village_id
        data.kelurahan = user.village_name or "Unknown"
        data.kecamatan = user.district_name or "Unknown"
        data.kota = user.regency_name or "Unknown"
        data.location_name = f"{data.kelurahan}, {data.kecamatan}, {data.kota}"

    new_report = FieldReport(
        petugas_id=user.id,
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
        impact_radius_km=data.impact_radius_km,
        description=data.description,
        photo_url=data.photo_url,
        status="active"
    )
    
    db.add(new_report)
    await db.commit()
    await db.refresh(new_report)
    
    # Auto-create an Alert from this field report
    try:
        from app.models.alert import Alert
        from datetime import timedelta
        
        severity_map = {"extreme": "extreme", "severe": "severe", "moderate": "moderate", "minor": "minor"}
        urgency_map = {"extreme": "immediate", "severe": "immediate", "moderate": "expected", "minor": "future"}
        disaster_labels = {"flood": "Banjir", "landslide": "Tanah Longsor", "earthquake": "Gempa Bumi", "fire": "Kebakaran", "other": "Bencana"}
        
        disaster_label = disaster_labels.get(data.disaster_type, "Bencana")
        loc_name = data.location_name or "Lokasi tidak diketahui"
        
        new_alert = Alert(
            zone_id=data.zone_id,
            severity=severity_map.get(data.severity, "moderate"),
            urgency=urgency_map.get(data.severity, "expected"),
            certainty="observed",
            headline=f"Laporan {disaster_label} di {loc_name}",
            description=data.description or f"Petugas melaporkan {disaster_label.lower()} di {loc_name}. Tingkat keparahan: {data.severity}.",
            instruction=f"Pantau area sekitar {loc_name}. Hubungi petugas untuk informasi lebih lanjut.",
            event_type=data.disaster_type,
            source="petugas_report",
            affected_areas=[loc_name],
            expires_at=datetime.utcnow() + timedelta(hours=24),
        )
        db.add(new_alert)
        await db.commit()
    except Exception:
        pass
    
    # Trigger AI Processing (non-blocking, ignore errors)
    try:
        await AIService.process_location_summary(db, data.location_name)
    except Exception:
        pass
    
    response = FieldReportResponse.model_validate(new_report, from_attributes=True)
    return response

@router.get("/field-reports", response_model=List[FieldReportResponse])
async def list_field_reports(
    location_name: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    disaster_type: Optional[str] = Query(None),
    user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if user.role not in ["petugas", "admin"]:
         raise HTTPException(status_code=403, detail="Akses ditolak")
         
    stmt = select(FieldReport).order_by(desc(FieldReport.created_at))
    
    if user.role == "petugas":
        stmt = stmt.where(FieldReport.petugas_id == user.id)
        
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
    user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(FieldReport).where(FieldReport.id == report_id)
    result = await db.execute(stmt)
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(status_code=404, detail="Laporan tidak ditemukan")
        
    if user.role == "petugas" and report.petugas_id != user.id:
         raise HTTPException(status_code=403, detail="Anda tidak memiliki akses")
         
    return report

@router.put("/field-reports/{report_id}", response_model=FieldReportResponse)
async def update_field_report(
    report_id: int,
    data: FieldReportUpdate,
    user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(FieldReport).where(FieldReport.id == report_id)
    result = await db.execute(stmt)
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(status_code=404, detail="Laporan tidak ditemukan")
        
    if user.role == "petugas" and report.petugas_id != user.id:
         raise HTTPException(status_code=403, detail="Anda tidak memiliki akses")
    
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(report, key, value)
        
    report.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(report)
    
    # Re-process AI Summary
    # ... placeholder

    return report

@router.delete("/field-reports/{report_id}", status_code=204)
async def delete_field_report(
    report_id: int,
    user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Delete a field report. Admin can delete any, petugas can only delete their own.
    """
    stmt = select(FieldReport).where(FieldReport.id == report_id)
    result = await db.execute(stmt)
    report = result.scalar_one_or_none()
    
    if not report:
        raise HTTPException(status_code=404, detail="Laporan tidak ditemukan")
        
    if user.role == "petugas" and report.petugas_id != user.id:
         raise HTTPException(status_code=403, detail="Anda tidak memiliki akses untuk menghapus laporan ini")
         
    await db.delete(report)
    await db.commit()
    return None

    await AIService.process_location_summary(db, report.location_name)
    
    return report


# ============ SHELTER MANAGEMENT ============

class OccupancyUpdate(BaseModel):
    """Schema for updating shelter occupancy"""
    current_occupancy: int = Field(..., ge=0, description="Jumlah pengungsi saat ini")

class StatusUpdate(BaseModel):
    """Schema for updating shelter open/closed status"""
    is_open: bool = Field(..., description="Status posko buka/tutup")


@router.get("/my-shelter")
async def get_my_shelter(
    user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get the shelter assigned to the logged-in petugas.
    """
    if user.role not in ["petugas", "admin"]:
        raise HTTPException(status_code=403, detail="Akses ditolak")

    if not user.assigned_shelter_id:
        raise HTTPException(
            status_code=404,
            detail="Anda belum ditugaskan ke shelter/posko manapun. Hubungi admin."
        )

    from app.models.shelter import Shelter as ShelterModel
    stmt = select(ShelterModel).where(ShelterModel.id == user.assigned_shelter_id)
    result = await db.execute(stmt)
    shelter = result.scalar_one_or_none()

    if not shelter:
        raise HTTPException(status_code=404, detail="Shelter tidak ditemukan di database")

    return {
        "id": shelter.id,
        "name": shelter.name,
        "address": shelter.address,
        "lat": shelter.lat,
        "lng": shelter.lng,
        "capacity": shelter.capacity,
        "current_occupancy": shelter.current_occupancy,
        "type": shelter.type,
        "facilities": shelter.facilities,
        "contact": shelter.contact,
        "is_open": shelter.is_open,
        "created_at": shelter.created_at.isoformat() if shelter.created_at else None,
        "updated_at": shelter.updated_at.isoformat() if shelter.updated_at else None
    }


@router.patch("/my-shelter/occupancy")
async def update_shelter_occupancy(
    data: OccupancyUpdate,
    user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Update jumlah pengungsi di posko yang ditugaskan.
    """
    if user.role not in ["petugas", "admin"]:
        raise HTTPException(status_code=403, detail="Akses ditolak")

    if not user.assigned_shelter_id:
        raise HTTPException(status_code=404, detail="Anda belum ditugaskan ke shelter manapun.")

    from app.models.shelter import Shelter as ShelterModel
    stmt = select(ShelterModel).where(ShelterModel.id == user.assigned_shelter_id)
    result = await db.execute(stmt)
    shelter = result.scalar_one_or_none()

    if not shelter:
        raise HTTPException(status_code=404, detail="Shelter tidak ditemukan")

    if data.current_occupancy > shelter.capacity:
        raise HTTPException(
            status_code=400,
            detail=f"Jumlah pengungsi ({data.current_occupancy}) melebihi kapasitas ({shelter.capacity})"
        )

    shelter.current_occupancy = data.current_occupancy
    shelter.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(shelter)

    return {
        "message": f"Okupansi shelter '{shelter.name}' berhasil diupdate menjadi {data.current_occupancy}/{shelter.capacity}",
        "shelter_id": shelter.id,
        "current_occupancy": shelter.current_occupancy,
        "capacity": shelter.capacity,
        "is_full": shelter.current_occupancy >= shelter.capacity,
        "updated_at": shelter.updated_at.isoformat() if shelter.updated_at else None
    }


@router.patch("/my-shelter/status")
async def update_shelter_status(
    data: StatusUpdate,
    user = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Toggle status buka/tutup posko yang ditugaskan.
    """
    if user.role not in ["petugas", "admin"]:
        raise HTTPException(status_code=403, detail="Akses ditolak")

    if not user.assigned_shelter_id:
        raise HTTPException(status_code=404, detail="Anda belum ditugaskan ke shelter manapun.")

    from app.models.shelter import Shelter as ShelterModel
    stmt = select(ShelterModel).where(ShelterModel.id == user.assigned_shelter_id)
    result = await db.execute(stmt)
    shelter = result.scalar_one_or_none()

    if not shelter:
        raise HTTPException(status_code=404, detail="Shelter tidak ditemukan")

    shelter.is_open = data.is_open
    shelter.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(shelter)

    status_text = "BUKA" if data.is_open else "TUTUP"
    return {
        "message": f"Status shelter '{shelter.name}' berhasil diubah menjadi {status_text}",
        "shelter_id": shelter.id,
        "is_open": shelter.is_open,
        "updated_at": shelter.updated_at.isoformat() if shelter.updated_at else None
    }

