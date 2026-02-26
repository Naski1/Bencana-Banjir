"""
Disaster Zones routes - Geospatial queries for zones
"""
from datetime import datetime
from typing import List, Optional
from math import radians, sin, cos, sqrt, atan2
import json

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, text
from geoalchemy2.functions import ST_DWithin, ST_Distance, ST_AsGeoJSON, ST_GeomFromGeoJSON

from app.core.database import get_db
from app.core.security import get_current_user, get_current_user_id
from app.models.user import User
from app.models.zone import DisasterZone
from app.models.report import Report, ReportStatus
from app.models.field_report import FieldReport
from app.models.river import River
from app.services.petabencana_service import fetch_flood_data
from app.schemas.zone import (
    ZoneCreate,
    ZoneResponse,
    ZoneNearby,
    ZoneNearbyResponse,
    RiskAssessment,
    ZoneSensorUpdate
)


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate distance between two points in kilometers"""
    R = 6371  # Earth's radius in kilometers
    
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    
    return R * c



router = APIRouter(prefix="/zones", tags=["Disaster Zones"])


@router.get("/nearby", response_model=List[ZoneNearbyResponse])
async def get_nearby_zones(
    lat: float = Query(..., ge=-90, le=90, description="Latitude"),
    lng: float = Query(..., ge=-180, le=180, description="Longitude"),
    radius: float = Query(10.0, ge=0.1, le=100, description="Radius in km"),
    disaster_type: Optional[str] = Query(None, description="Filter by disaster type"),
    db: AsyncSession = Depends(get_db)
):
    """
    Find disaster zones near a location.
    
    - **lat**: Latitude of the search point
    - **lng**: Longitude of the search point
    - **radius**: Search radius in kilometers (default 10km)
    - **disaster_type**: Optional filter (flood, earthquake, etc.)
    """
    from app.core.config import settings
    is_sqlite = settings.database_url.startswith("sqlite")
    
    if is_sqlite:
        # Bounding box fallback for SQLite
        lat_delta = radius / 111.0
        lng_delta = radius / 100.0
        
        query = select(DisasterZone).where(
            DisasterZone.is_active == True,
            DisasterZone.lat >= lat - lat_delta,
            DisasterZone.lat <= lat + lat_delta,
            DisasterZone.lng >= lng - lng_delta,
            DisasterZone.lng <= lng + lng_delta
        )
        # Dummy distance_km
        query = query.add_columns(func.abs(DisasterZone.lat - lat).label("distance_km"))
    else:
        # Convert radius from km to meters
        radius_meters = radius * 1000
        point = f"SRID=4326;POINT({lng} {lat})"
        
        # Build query
        query = select(
            DisasterZone,
            (ST_Distance(
                DisasterZone.geometry,
                func.ST_GeogFromText(point)
            ) / 1000).label("distance_km")
        ).where(
            DisasterZone.is_active == True,
            ST_DWithin(
                DisasterZone.geometry,
                func.ST_GeogFromText(point),
                radius_meters
            )
        )
    
    if disaster_type:
        query = query.where(DisasterZone.disaster_type == disaster_type)
    
    if not is_sqlite:
        query = query.order_by("distance_km")
    
    result = await db.execute(query)
    rows = result.all()
    
    zones = []
    for zone, distance_km in rows:
        zones.append(ZoneNearbyResponse(
            id=zone.id,
            name=zone.name,
            description=zone.description,
            disaster_type=zone.disaster_type,
            risk_level=zone.risk_level,
            is_active=zone.is_active,
            sensor_data=zone.sensor_data,
            ai_risk_score=zone.ai_risk_score,
            ai_last_updated=zone.ai_last_updated,
            created_at=zone.created_at,
            updated_at=zone.updated_at,
            distance_km=round(distance_km, 2) if distance_km is not None else 0.0,
            center_lat=zone.lat,
            center_lng=zone.lng,
            river_id=zone.river_id
        ))

    # --- INTEGRATION: Fetch Real-time Field Reports as "Temporary Zones" ---
    # Only fetch active reports (Pending/Verified) from last 24 hours
    try:
        from datetime import timedelta
        cutoff_time = datetime.utcnow() - timedelta(hours=24)
        
        if is_sqlite:
             # Bounding box for Reports
            report_query = select(Report).where(
                Report.status.in_([ReportStatus.PENDING, ReportStatus.VERIFIED]),
                Report.created_at >= cutoff_time,
                Report.latitude >= lat - lat_delta,
                Report.latitude <= lat + lat_delta,
                Report.longitude >= lng - lng_delta,
                Report.longitude <= lng + lng_delta
            )
            report_query = report_query.add_columns(func.abs(Report.latitude - lat).label("distance_km"))
        else:
             # PostGIS for Reports
            report_query = select(
                Report,
                (ST_Distance(Report.location, func.ST_GeogFromText(point)) / 1000).label("distance_km")
            ).where(
                Report.status.in_([ReportStatus.PENDING, ReportStatus.VERIFIED]),
                Report.created_at >= cutoff_time,
                ST_DWithin(Report.location, func.ST_GeogFromText(point), radius_meters)
            )

        if disaster_type:
            report_query = report_query.where(Report.type == disaster_type)

        report_result = await db.execute(report_query)
        report_rows = report_result.all()

        for report, distance_km in report_rows:
            # Map Report -> Zone
            # We use a high ID range for reports to avoid collision (e.g. 1,000,000+)
            
            # Determine Risk Level based on validation
            risk = 3 # Default medium for pending
            if report.status == ReportStatus.VERIFIED:
                risk = 4 # High for verified
            
            # Use AI analysis if available
            if report.ai_damage_analysis:
                damage = report.ai_damage_analysis.get('damage_level', 'unknown')
                if damage == 'severe': risk = 5
                elif damage == 'moderate': risk = 4
                elif damage == 'minor': risk = 3

            zones.append(ZoneNearbyResponse(
                id=1000000 + report.id, # Temporary ID offset
                name=f"Laporan: {report.title}",
                description=f"{report.description} (Sumber: Laporan Warga/Petugas)",
                disaster_type=report.type,
                risk_level=risk,
                is_active=True,
                sensor_data={
                    "source": "field_report",
                    "report_id": report.id,
                    "reporter": str(report.user_id),
                    "water_level_cm": report.ai_damage_analysis.get('water_level_cm') if report.ai_damage_analysis else None
                },
                ai_risk_score=report.ai_damage_analysis.get('confidence') if report.ai_damage_analysis else 0.0,
                ai_last_updated=report.created_at, # Use report time
                created_at=report.created_at,
                updated_at=report.updated_at,
                distance_km=round(distance_km, 2) if distance_km is not None else 0.0,
                center_lat=report.latitude,
                center_lng=report.longitude
            ))
            
    except Exception as e:
        print(f"Error fetching crowdsourced reports for zones: {e}")
        pass

    # --- INTEGRATION: Field Reports (Petugas) ---
    try:
        if is_sqlite:
            field_query = select(FieldReport).where(
                FieldReport.status == "active",
                FieldReport.lat >= lat - lat_delta,
                FieldReport.lat <= lat + lat_delta,
                FieldReport.lng >= lng - lng_delta,
                FieldReport.lng <= lng + lng_delta
            )
            field_query = field_query.add_columns(func.abs(FieldReport.lat - lat).label("distance_km"))
        else:
             # Assuming FieldReport has geometry if we added it, but model shows lat/lng columns.
             # PostGIS would use logic similar to others if converted to geometry, but let's stick to lat/lng for simplicity or consistency.
             # Actually FieldReport model doesn't have 'location' Geometry column in what I viewed!
             # So for PostGIS we'd construct point on fly.
             field_query = select(
                FieldReport,
                 (func.ST_Distance(
                     func.ST_SetSRID(func.ST_MakePoint(FieldReport.lng, FieldReport.lat), 4326),
                     func.ST_GeogFromText(point)
                 ) / 1000).label("distance_km")
             ).where(
                 FieldReport.status == "active",
                 func.ST_DWithin(
                     func.ST_SetSRID(func.ST_MakePoint(FieldReport.lng, FieldReport.lat), 4326),
                     func.ST_GeogFromText(point),
                     radius_meters
                 )
             )

        if disaster_type:
            field_query = field_query.where(FieldReport.disaster_type == disaster_type)
            
        field_result = await db.execute(field_query)
        field_rows = field_result.all()
        
        for rep, distance_km in field_rows:
            # Map severity to risk
            sev_map = {'minor': 2, 'moderate': 3, 'severe': 4, 'extreme': 5}
            risk = sev_map.get(rep.severity, 3)
            
            zones.append(ZoneNearbyResponse(
                id=3000000 + rep.id,
                name=f"DARURAT: {rep.disaster_type.upper()}",
                description=f"{rep.description} (Laporan: {rep.location_name})",
                disaster_type=rep.disaster_type,
                risk_level=risk,
                is_active=True,
                sensor_data={
                    "source": "petugas_report",
                    "petugas_id": str(rep.petugas_id),
                    "water_level_cm": rep.water_level_cm,
                    "affected_people": rep.affected_people
                },
                ai_risk_score=0.95, # High confidence for officers
                ai_last_updated=rep.created_at,
                created_at=rep.created_at,
                updated_at=rep.updated_at,
                distance_km=round(distance_km, 2) if distance_km is not None else 0.0,
                center_lat=rep.lat,
                center_lng=rep.lng
            ))
    except Exception as e:
        print(f"Error fetching field officer reports: {e}")
        pass

    # --- INTEGRATION: PetaBencana.id ---
    try:
        # Default to East Java (ID-JI) if Paiton, or Jakarta (ID-JK) if close to Jakarta
        # Simple heuristic: if lng < 108 -> Jakarta, else -> East Java
        admin_code = "ID-JK" if lng < 108 else "ID-JI"
        
        # Only fetch if looking for floods or all types
        if not disaster_type or disaster_type == "flood":
            petabencana_data = await fetch_flood_data(admin_code=admin_code)
            
            if petabencana_data and "floods" in petabencana_data:
                floods = petabencana_data["floods"]
                for i, flood in enumerate(floods):
                    # Extract coordinates
                    f_lat, f_lng = 0.0, 0.0
                    geom = flood.get("geometry", {})
                    coords = geom.get("coordinates", [])
                    
                    if not coords: continue

                    try:
                        if geom.get("type") == "Point":
                            f_lng, f_lat = coords
                        elif geom.get("type") == "Polygon":
                            # First point of first ring
                            f_lng, f_lat = coords[0][0]
                        elif geom.get("type") == "MultiPolygon":
                             # First point of first ring of first polygon
                            f_lng, f_lat = coords[0][0][0]
                    except:
                        continue
                        
                    # Calculate distance
                    dist = haversine_distance(lat, lng, f_lat, f_lng)
                    
                    if dist <= radius:
                        state_val = flood.get('state', 1)
                        # Map state to risk_level (1-5)
                        risk_map = {1: 2, 2: 3, 3: 4, 4: 5}
                        
                        zones.append(ZoneNearbyResponse(
                            id=2000000 + i + int(dist*100), # Mock ID
                            name=f"Banjir: {flood.get('area_name', 'Tidak Diketahui')}",
                            description=f"{flood.get('state_description','')} (Sumber: PetaBencana.id)",
                            disaster_type="flood",
                            risk_level=risk_map.get(state_val, 2),
                            is_active=True,
                            sensor_data={
                                "source": "petabencana",
                                "last_updated": flood.get('last_updated'),
                                "parent": flood.get('parent_name')
                            },
                            ai_risk_score=0.9, # Trusted source
                            ai_last_updated=datetime.utcnow(),
                            created_at=datetime.utcnow(),
                            updated_at=datetime.utcnow(),
                            distance_km=round(dist, 2),
                            center_lat=f_lat,
                            center_lng=f_lng
                        ))

    except Exception as e:
        print(f"Error fetching PetaBencana data: {e}")
        pass

    # Sort combined list by distance
    zones.sort(key=lambda x: x.distance_km)

    return zones


@router.get("/{zone_id}", response_model=ZoneResponse)
async def get_zone(
    zone_id: int,
    db: AsyncSession = Depends(get_db)
):
    """
    Get details of a specific disaster zone.
    """
    result = await db.execute(
        select(DisasterZone).where(DisasterZone.id == zone_id)
    )
    zone = result.scalar_one_or_none()
    
    if not zone:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Zona tidak ditemukan"
        )
    
    return zone


@router.post("/", response_model=ZoneResponse, status_code=status.HTTP_201_CREATED)
async def create_zone(
    zone_data: ZoneCreate,
    current_user: User = Depends(get_current_user), # Changed to get full user object
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new disaster zone. 
    If name/geometry missing, auto-fills from User's assigned region.
    Triggers evacuation calculation if >3 reports in same village.
    """
    from app.core.config import settings
    is_sqlite = settings.database_url.startswith("sqlite")
    
    # Auto-fill Name and Location if missing
    if not zone_data.name:
        if current_user.village_name:
            zone_data.name = f"Zona Bahaya: {current_user.village_name}"
        else:
            zone_data.name = "Zona Bahaya (Tanpa Nama)"

    # Handle Geometry
    geometry_val = None
    fallback_lat = zone_data.center_lat
    fallback_lng = zone_data.center_lng

    if zone_data.geometry:
        # Use provided geometry
        try:
            coords = zone_data.geometry.get("coordinates", [])[0][0]
            fallback_lng, fallback_lat = coords
        except:
            pass
        
        if not is_sqlite:
             geometry_val = func.ST_GeomFromGeoJSON(str(zone_data.geometry))
        else:
             geometry_val = json.dumps(zone_data.geometry)
    
    elif fallback_lat and fallback_lng:
        # Create small radius polygon from center point if only lat/lng provided
        delta = 0.005 # ~500m
        zone_data.geometry = {
            "type": "Polygon",
            "coordinates": [[
                [fallback_lng - delta, fallback_lat - delta],
                [fallback_lng + delta, fallback_lat - delta],
                [fallback_lng + delta, fallback_lat + delta],
                [fallback_lng - delta, fallback_lat + delta],
                [fallback_lng - delta, fallback_lat - delta]
            ]]
        }
        if not is_sqlite:
             geometry_val = func.ST_GeomFromGeoJSON(str(zone_data.geometry))
        else:
             geometry_val = json.dumps(zone_data.geometry)
    else:
        # No location data at all? 
        # For now, just create it without geometry (Global Alert) or reject?
        # User said "langsung ngambil dari wilayah tugas".
        # If frontend doesn't send lat/lng, we rely on text name.
        pass

    # Create zone
    new_zone = DisasterZone(
        name=zone_data.name,
        description=zone_data.description,
        disaster_type=zone_data.disaster_type,
        risk_level=zone_data.risk_level,
        geometry=geometry_val,
        lat=fallback_lat,
        lng=fallback_lng,
        sensor_data=zone_data.sensor_data,
        is_active=True,
        # Store metadata for crowdsourcing logic
        ai_risk_score=1.0 if current_user.role == "admin" else 0.8
    )

    # --- RIVER AUTO-DETECTION ---
    # If flood, check distance to known rivers
    if zone_data.disaster_type == 'flood' and fallback_lat and fallback_lng:
        try:
            # Simple check: Iterate all rivers and check distance to path points
            # In production with PostGIS, use ST_DWithin(River.path, zone.point)
            
            stmt = select(River)
            r_result = await db.execute(stmt)
            rivers = r_result.scalars().all()
            
            nearest_river = None
            min_dist = float('inf')
            
            for river in rivers:
                if not river.path_coordinates: continue
                
                # Check distance to each point in path
                # Optimization: In real app, use spatial index
                for point in river.path_coordinates:
                    # point is [lat, lng]
                    dist = haversine_distance(fallback_lat, fallback_lng, point[0], point[1])
                    if dist < min_dist:
                        min_dist = dist
                        nearest_river = river
            
            # Threshold: 1km (0.5 km might be too tight if river path is sparse)
            if nearest_river and min_dist <= 1.0: 
                new_zone.river_id = nearest_river.id
                # Append info to description for clarity
                new_zone.description = (new_zone.description or "") + f" [Terdeteksi dekat {nearest_river.name}]"
                print(f"Auto-associated zone with river: {nearest_river.name} (Dist: {min_dist:.2f}km)")

        except Exception as e:
            print(f"Error in river auto-detection: {e}")

    
    db.add(new_zone)
    await db.commit()
    await db.refresh(new_zone)

    # --- CROWDSOURCING LOGIC (3-Petugas Rule) ---
    # Check if 3 reports exist in same village within last 1 hour
    try:
        from datetime import timedelta
        one_hour_ago = datetime.utcnow() - timedelta(hours=1)
        
        # We search by name prefix since we auto-named it "Zona Bahaya: [Village]"
        # Or ideally we should have stored village_id. 
        # Using name match is "good enough" for this specific user request.
        search_pattern = f"{current_user.village_name}%" if current_user.village_name else None
        
        if search_pattern:
            stmt = select(func.count(DisasterZone.id)).where(
                DisasterZone.name.like(f"%{current_user.village_name}%"),
                DisasterZone.created_at >= one_hour_ago,
                DisasterZone.is_active == True
            )
            result = await db.execute(stmt)
            count = result.scalar()
            
            if count and count >= 3:
                # TRIGGER BEST EVACUATION LOGIC
                print(f"⚠️ HIGH ALERT: {count} reports in {current_user.village_name}! Triggering Evacuation Calculation...")
                # In real app: Push Notification, Calculate Routes, etc.
                new_zone.description += " [STATUS: SIAGA 1 - EVAKUASI DIPERLUKAN]"
                new_zone.risk_level = 5
                await db.commit()
                await db.refresh(new_zone)

    except Exception as e:
        print(f"Error in crowdsourcing toggle: {e}")

    return new_zone


@router.patch("/{zone_id}/sensors", response_model=ZoneResponse)
async def update_zone_sensors(
    zone_id: int,
    sensor_data: ZoneSensorUpdate,
    db: AsyncSession = Depends(get_db)
):
    """
    Update sensor data for a zone.
    
    This is typically called by IoT sensors or external data feeds.
    """
    result = await db.execute(
        select(DisasterZone).where(DisasterZone.id == zone_id)
    )
    zone = result.scalar_one_or_none()
    
    if not zone:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Zona tidak ditemukan"
        )
    
    # Update sensor data (merge with existing)
    current_data = zone.sensor_data or {}
    current_data.update(sensor_data.sensor_data)
    zone.sensor_data = current_data
    zone.updated_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(zone)
    
    return zone
