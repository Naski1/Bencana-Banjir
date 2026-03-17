"""
Reverse geocoding service — converts lat/lng coordinates to address details.
Uses OpenStreetMap Nominatim (free, no API key required).
"""
import httpx
import logging
import time

logger = logging.getLogger(__name__)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"

_GEO_CACHE = {}
_GEO_CACHE_TTL = 3600 * 24 # Cache for 24 hours (locations don't change names often)

async def reverse_geocode(lat: float, lng: float) -> dict:
    """
    Convert lat/lng to address components.
    Returns dict with keys: village, district, city, province, display_name
    Returns empty dict on failure.
    """
    cache_key = f"{round(lat, 2)}_{round(lng, 2)}"
    now = time.time()
    
    if cache_key in _GEO_CACHE:
        cached_data, timestamp = _GEO_CACHE[cache_key]
        if now - timestamp < _GEO_CACHE_TTL:
            return cached_data

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(NOMINATIM_URL, params={
                "lat": lat,
                "lon": lng,
                "format": "json",
                "addressdetails": 1,
                "accept-language": "id",
            }, headers={
                "User-Agent": "AquaSentinel-DisasterApp/1.0"
            })
            resp.raise_for_status()
            data = resp.json()

        addr = data.get("address", {})
        
        # Extract address components (Nominatim field names vary)
        village = (
            addr.get("village")
            or addr.get("suburb")
            or addr.get("neighbourhood")
            or addr.get("hamlet")
            or ""
        )
        district = (
            addr.get("county")
            or addr.get("city_district")
            or addr.get("subdistrict")
            or ""
        )
        city = (
            addr.get("city")
            or addr.get("town")
            or addr.get("municipality")
            or addr.get("regency")
            or ""
        )
        province = addr.get("state") or ""

        result = {
            "village": village,
            "district": district,
            "city": city,
            "province": province,
            "display_name": data.get("display_name", ""),
        }
        
        _GEO_CACHE[cache_key] = (result, time.time())
        return result

    except Exception as e:
        logger.warning(f"Reverse geocode failed for ({lat}, {lng}): {e}")
        return {}
