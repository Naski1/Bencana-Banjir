"""
PetaBencana.id Data Service - Fetch real-time flood and disaster report data
from PetaBencana.id Open API
"""
import httpx
from datetime import datetime
from typing import List, Dict, Any, Optional


# PetaBencana.id API Base URL
PETABENCANA_BASE_URL = "https://data.petabencana.id"

# Admin codes for Indonesian regions
ADMIN_CODES = {
    "jakarta": "ID-JK",
    "bandung": "ID-JB",
    "surabaya": "ID-JI",
    "semarang": "ID-JT",
    "medan": "ID-SU",
    "makassar": "ID-SN",
    "palembang": "ID-SS",
}

# Flood state descriptions
FLOOD_STATE_DESC = {
    1: "Banjir - Waspada (10-70 cm)",
    2: "Banjir - Siaga (70-150 cm)",
    3: "Banjir - Siaga (150-250 cm)",
    4: "Banjir - Awas (> 250 cm)",
}


async def fetch_flood_data(admin_code: str = "ID-JK", minimum_state: int = 1) -> Optional[Dict[str, Any]]:
    """
    Ambil data banjir real-time dari PetaBencana.id.

    Args:
        admin_code: Kode wilayah administrasi (default: Jakarta "ID-JK")
        minimum_state: State minimum banjir (1-4)

    Returns: Dict dengan data banjir atau None jika gagal.
    """
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                f"{PETABENCANA_BASE_URL}/floods",
                params={
                    "admin": admin_code,
                    "minimum_state": minimum_state,
                }
            )
            response.raise_for_status()
            data = response.json()

            floods = []
            status_summary = data.get("statusCode", 200)
            result = data.get("result", {})

            if isinstance(result, dict):
                geojson = result
                features = geojson.get("features", []) if isinstance(geojson, dict) else []

                for feature in features:
                    props = feature.get("properties", {})
                    geometry = feature.get("geometry", {})

                    state = props.get("state", 0)
                    area_name = props.get("area_name", "Unknown")
                    parent_name = props.get("parent_name", "")
                    last_updated = props.get("last_updated", "")

                    floods.append({
                        "area_name": area_name,
                        "parent_name": parent_name,
                        "state": state,
                        "state_description": FLOOD_STATE_DESC.get(state, f"State {state}"),
                        "last_updated": last_updated,
                        "geometry": geometry,
                    })

            return {
                "admin_code": admin_code,
                "total_flooded_areas": len(floods),
                "floods": floods,
                "source": "PetaBencana.id",
                "fetched_at": datetime.utcnow().isoformat(),
            }
    except Exception as e:
        print(f"❌ Error fetching flood data: {e}")
        return None


async def fetch_recent_reports(timeperiod: int = 3600) -> List[Dict[str, Any]]:
    """
    Ambil laporan bencana terbaru dari PetaBencana.id (crowdsourced).

    Args:
        timeperiod: Periode waktu dalam detik (default: 3600 = 1 jam terakhir)

    Returns: List of report dicts.
    """
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                f"{PETABENCANA_BASE_URL}/reports",
                params={"timeperiod": timeperiod}
            )
            response.raise_for_status()
            data = response.json()

            reports = []
            result = data.get("result", {})

            if isinstance(result, dict):
                features = result.get("features", []) if isinstance(result, dict) else []

                for feature in features:
                    props = feature.get("properties", {})
                    geometry = feature.get("geometry", {})

                    coords = geometry.get("coordinates", [0, 0])

                    reports.append({
                        "pkey": props.get("pkey", ""),
                        "title": props.get("title", "Laporan Bencana"),
                        "text": props.get("text", ""),
                        "disaster_type": props.get("disaster_type", "flood"),
                        "source": props.get("source", ""),
                        "status": props.get("status", ""),
                        "created_at": props.get("created_at", ""),
                        "image_url": props.get("image_url", ""),
                        "koordinat": {
                            "lat": coords[1] if len(coords) > 1 else 0,
                            "lng": coords[0] if len(coords) > 0 else 0,
                        },
                    })

            return reports
    except Exception as e:
        print(f"❌ Error fetching reports: {e}")
        return []


def convert_flood_to_alerts(flood_data: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Konversi data banjir dari PetaBencana.id menjadi format alert
    yang kompatibel dengan sistem peringatan kita.
    """
    if not flood_data or not flood_data.get("floods"):
        return []

    alerts = []
    for i, flood in enumerate(flood_data["floods"], start=1):
        state = flood.get("state", 1)

        # Map state to severity
        severity_map = {1: "minor", 2: "moderate", 3: "severe", 4: "extreme"}
        severity = severity_map.get(state, "minor")

        # Map state to urgency
        urgency_map = {1: "expected", 2: "expected", 3: "immediate", 4: "immediate"}
        urgency = urgency_map.get(state, "expected")

        alerts.append({
            "id": 1000 + i,
            "identifier": f"flood-petabencana-{i:03d}",
            "severity": severity,
            "urgency": urgency,
            "headline": f"🌊 BANJIR {flood['state_description']} - {flood['area_name']}",
            "description": (
                f"Status banjir di {flood['area_name']}, {flood.get('parent_name', '')}. "
                f"Level: {flood['state_description']}. "
                f"Terakhir diperbarui: {flood.get('last_updated', 'N/A')}"
            ),
            "event_type": "flood",
            "source": "PetaBencana.id",
            "sent_at": flood.get("last_updated", datetime.utcnow().isoformat()),
        })

    return alerts
