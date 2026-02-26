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


async def fetch_weather_forecast(adm4_code: str = "31.71.01.1001") -> Optional[Dict[str, Any]]:
    """
    Ambil prakiraan cuaca dari BMKG berdasarkan kode wilayah administrasi.

    Default kode: 31.71.01.1001 (Gambir, Jakarta Pusat)

    Kode wilayah umum Jakarta:
    - 31.71.01.1001 = Gambir, Jakarta Pusat
    - 31.72.01.1001 = Koja, Jakarta Utara
    - 31.73.01.1001 = Cempaka Putih, Jakarta Pusat
    - 31.74.01.1001 = Matraman, Jakarta Timur
    - 31.75.01.1001 = Pesanggrahan, Jakarta Selatan

    Returns: Dict prakiraan cuaca atau None jika gagal.
    """
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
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
                                    "datetime_local": entry.get("local_datetime", ""),
                                    "suhu": entry.get("t", None),
                                    "kelembapan": entry.get("hu", None),
                                    "cuaca": entry.get("weather_desc", ""),
                                    "cuaca_en": entry.get("weather_desc_en", ""),
                                    "kecepatan_angin": entry.get("ws", None),
                                    "arah_angin": entry.get("wd", ""),
                                    "tutupan_awan": entry.get("tcc", None),
                                    "jarak_pandang": entry.get("vs_text", ""),
                                    "image": entry.get("image", ""),
                                })

            return {
                "lokasi": location_info,
                "prakiraan": forecasts,
                "source": "BMKG",
                "fetched_at": datetime.utcnow().isoformat(),
            }
    except Exception as e:
        print(f"❌ Error fetching weather forecast: {e}")
        return None
