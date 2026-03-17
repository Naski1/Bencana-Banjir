"""
BMKG Data Service - Fetch real-time earthquake and weather data
from BMKG (Badan Meteorologi, Klimatologi, dan Geofisika) public API
"""
import httpx
from datetime import datetime
from typing import List, Dict, Any, Optional


# BMKG Public API Endpoints
BMKG_BASE_URL = "https://data.bmkg.go.id/DataMKG/TEWS"
BMKG_WEATHER_URL = "https://api.bmkg.go.id/publik/prakiraan-cuaca"

ENDPOINTS = {
    "auto_gempa": f"{BMKG_BASE_URL}/autogempa.json",
    "gempa_terkini": f"{BMKG_BASE_URL}/gempaterkini.json",
    "gempa_dirasakan": f"{BMKG_BASE_URL}/gempadirasakan.json",
}


async def fetch_latest_earthquake() -> Optional[Dict[str, Any]]:
    """
    Ambil data gempa terbaru dari BMKG.
    Returns: Dict dengan info gempa terkini atau None jika gagal.
    """
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(ENDPOINTS["auto_gempa"])
            response.raise_for_status()
            data = response.json()

            gempa = data.get("Infogempa", {}).get("gempa", {})
            if not gempa:
                return None

            return {
                "tanggal": gempa.get("Tanggal", ""),
                "jam": gempa.get("Jam", ""),
                "datetime": gempa.get("DateTime", ""),
                "magnitude": gempa.get("Magnitude", ""),
                "kedalaman": gempa.get("Kedalaman", ""),
                "koordinat": {
                    "lat": gempa.get("Lintang", ""),
                    "lng": gempa.get("Bujur", ""),
                },
                "wilayah": gempa.get("Wilayah", ""),
                "potensi": gempa.get("Potensi", ""),
                "dirasakan": gempa.get("Dirasakan", ""),
                "shakemap": f"{BMKG_BASE_URL}/{gempa.get('Shakemap', '')}" if gempa.get("Shakemap") else None,
                "source": "BMKG",
                "fetched_at": datetime.utcnow().isoformat(),
            }
    except Exception as e:
        print(f"❌ Error fetching latest earthquake: {e}")
        return None


async def fetch_recent_earthquakes() -> List[Dict[str, Any]]:
    """
    Ambil 15 gempa terkini M5+ dari BMKG.
    Returns: List of earthquake dicts.
    """
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(ENDPOINTS["gempa_terkini"])
            response.raise_for_status()
            data = response.json()

            gempa_list = data.get("Infogempa", {}).get("gempa", [])
            results = []
            for gempa in gempa_list:
                results.append({
                    "tanggal": gempa.get("Tanggal", ""),
                    "jam": gempa.get("Jam", ""),
                    "datetime": gempa.get("DateTime", ""),
                    "magnitude": gempa.get("Magnitude", ""),
                    "kedalaman": gempa.get("Kedalaman", ""),
                    "koordinat": {
                        "lat": gempa.get("Lintang", ""),
                        "lng": gempa.get("Bujur", ""),
                    },
                    "wilayah": gempa.get("Wilayah", ""),
                    "potensi": gempa.get("Potensi", ""),
                    "source": "BMKG",
                })
            return results
    except Exception as e:
        print(f"❌ Error fetching recent earthquakes: {e}")
        return []


async def fetch_felt_earthquakes() -> List[Dict[str, Any]]:
    """
    Ambil 15 gempa yang dirasakan dari BMKG.
    Returns: List of felt earthquake dicts.
    """
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(ENDPOINTS["gempa_dirasakan"])
            response.raise_for_status()
            data = response.json()

            gempa_list = data.get("Infogempa", {}).get("gempa", [])
            results = []
            for gempa in gempa_list:
                results.append({
                    "tanggal": gempa.get("Tanggal", ""),
                    "jam": gempa.get("Jam", ""),
                    "datetime": gempa.get("DateTime", ""),
                    "magnitude": gempa.get("Magnitude", ""),
                    "kedalaman": gempa.get("Kedalaman", ""),
                    "koordinat": {
                        "lat": gempa.get("Lintang", ""),
                        "lng": gempa.get("Bujur", ""),
                    },
                    "wilayah": gempa.get("Wilayah", ""),
                    "dirasakan": gempa.get("Dirasakan", ""),
                    "source": "BMKG",
                })
            return results
    except Exception as e:
        print(f"❌ Error fetching felt earthquakes: {e}")
        return []


# Cache definitions
_WEATHER_CACHE = {}
_CACHE_TTL = 1800 # 30 minutes in seconds

async def fetch_weather_forecast(
    adm4_code: Optional[str] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None
) -> Optional[Dict[str, Any]]:
    """
    Ambil prakiraan cuaca dari BMKG berdasarkan kode wilayah atau koordinat.
    Jika koordinat diberikan, gunakan reverse geocode untuk info lokasi.

    Default kode: 31.71.01.1001 (Gambir, Jakarta Pusat)
    """
    import time
    
    # Fallback default code (Gambir, Jakarta Pusat - highly stable)
    if not adm4_code and not (lat and lng):
        adm4_code = "31.71.01.1001"
    
    # If coords but no specific code yet, use a stable default for the API request
    if not adm4_code:
        adm4_code = "31.71.01.1001"
        
    safe_lat = round(lat, 2) if lat else "none"
    safe_lng = round(lng, 2) if lng else "none"
    cache_key = f"{adm4_code}_{safe_lat}_{safe_lng}"
    now = time.time()
    
    # Check cache
    if cache_key in _WEATHER_CACHE:
        cached_data, timestamp = _WEATHER_CACHE[cache_key]
        if now - timestamp < _CACHE_TTL:
            return cached_data

    print(f"🌦️ Fetching BMKG weather for adm4: {adm4_code}")
    location_label = None
    if lat and lng:
        from app.services.geocode_service import reverse_geocode
        geo = await reverse_geocode(lat, lng)
        if geo:
            location_label = {
                "provinsi": geo.get("province", ""),
                "kota": geo.get("city", ""),
                "kecamatan": geo.get("district", ""),
                "desa": geo.get("village", ""),
                "name": f"{geo.get('city') or geo.get('district') or geo.get('province')}"
            }

    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7",
            "Origin": "https://api.bmkg.go.id",
            "Refere": "https://api.bmkg.go.id/"
        }
        async with httpx.AsyncClient(timeout=15.0, headers=headers) as client:
            response = await client.get(
                BMKG_WEATHER_URL,
                params={"adm4": adm4_code}
            )
            response.raise_for_status()
            data = response.json()

            # Parse BMKG weather response
            forecasts = []
            location_info = {}

            if isinstance(data, dict) and "data" in data:
                raw_data = data["data"]
                if isinstance(raw_data, list) and len(raw_data) > 0:
                    location = raw_data[0].get("lokasi", {})
                    location_info = {
                        "provinsi": location.get("provinsi", ""),
                        "kota": location.get("kotkab", ""),
                        "kecamatan": location.get("kecamatan", ""),
                        "desa": location.get("desa", ""),
                    }

                    cuaca_list = raw_data[0].get("cuaca", [])
                    for day_group in cuaca_list:
                        if isinstance(day_group, list):
                            for entry in day_group:
                                forecasts.append({
                                    "datetime_utc": entry.get("utc_datetime", ""),
                                    "local_datetime": entry.get("local_datetime", ""),
                                    "temperature": entry.get("t", None),
                                    "humidity": entry.get("hu", None),
                                    "weather_desc": entry.get("weather_desc", ""),
                                    "weather_desc_en": entry.get("weather_desc_en", ""),
                                    "wind_speed": entry.get("ws", None),
                                    "wind_direction": entry.get("wd", ""),
                                    "visibility": entry.get("vs_text", ""),
                                    "image": entry.get("image", ""),
                                })

            
            result = {
                "location": {
                    "name": loc_data.get("name", loc_data.get("kota", loc_data.get("provinsi", ""))),
                    "province": loc_data.get("provinsi", ""),
                    "city": loc_data.get("kota", ""),
                    "district": loc_data.get("kecamatan", ""),
                },
                "current": forecasts[0] if forecasts else None,
                "forecasts": forecasts,
                "source": "BMKG",
                "fetched_at": datetime.utcnow().isoformat(),
            }
            
            # Save to cache
            _WEATHER_CACHE[cache_key] = (result, time.time())
            return result
            
    except httpx.HTTPStatusError as e:
        print(f"❌ BMKG API Error ({e.response.status_code}): {e.response.text}")
        return None
    except Exception as e:
        print(f"❌ Error fetching BMKG weather forecast: {str(e)}")
        
    # FALLBACK TO OPEN-METEO
    print(f"🌦️ Falling back to Open-Meteo for {lat}, {lng}")
    try:
        # Require coordinates for open-meteo
        if not lat or not lng:
            lat, lng = -6.17, 106.82 # default jakarta
            
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat,
                    "longitude": lng,
                    "current_weather": True,
                    "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,weathercode",
                    "timezone": "Asia/Jakarta"
                }
            )
            resp.raise_for_status()
            om_data = resp.json()
            
            # WMO Weather interpretation codes (0-99)
            def wmo_to_desc(code):
                if code == 0: return "Cerah"
                if code in [1, 2, 3]: return "Berawan"
                if code in [45, 48]: return "Kabut"
                if code in [51, 53, 55, 56, 57]: return "Gerimis"
                if code in [61, 63, 65, 66, 67]: return "Hujan Ringan"
                if code in [80, 81, 82]: return "Hujan Sedang"
                if code in [71, 73, 75, 77, 85, 86]: return "Salju"
                if code in [95, 96, 99]: return "Hujan Petir"
                return "Berawan"
            
            curr = om_data.get("current_weather", {})
            current = {
                "datetime_utc": curr.get("time", ""),
                "local_datetime": curr.get("time", ""),
                "temperature": curr.get("temperature", ""),
                "humidity": 70, # approximation
                "weather_desc": wmo_to_desc(curr.get("weathercode", 0)),
                "wind_speed": curr.get("windspeed", 0),
            }
            
            loc_data = location_label or {}
            result = {
                "location": {
                    "name": loc_data.get("name", loc_data.get("kota", loc_data.get("provinsi", "Jakarta"))),
                    "province": loc_data.get("provinsi", "DKI Jakarta"),
                    "city": loc_data.get("kota", "Jakarta Pusat"),
                    "district": loc_data.get("kecamatan", ""),
                },
                "current": current,
                "forecasts": [current], # simplified
                "source": "Open-Meteo",
                "fetched_at": datetime.utcnow().isoformat(),
            }
            
            _WEATHER_CACHE[cache_key] = (result, time.time())
            return result
            
    except Exception as fallback_err:
        print(f"❌ Open-Meteo Fallback Error: {fallback_err}")
        return None
