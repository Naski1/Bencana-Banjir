"""
Service for Indonesian administrative region validation and proxy.
Uses retry logic and in-memory caching for reliability.
"""
import httpx
import asyncio
from fastapi import HTTPException
from app.core.config import settings

# In-memory cache to avoid repeated API calls
_region_cache = {}

async def _fetch_with_retry(url: str, max_retries: int = 3) -> list:
    """
    Fetch JSON from EMSIFA API with retry logic and caching.
    Returns parsed JSON (list) or empty list on failure.
    """
    # Check in-memory cache first
    if url in _region_cache:
        return _region_cache[url]

    headers = {"User-Agent": "AplikasiBencanaBanjir/1.0"}

    for attempt in range(max_retries):
        try:
            async with httpx.AsyncClient(timeout=20.0, headers=headers) as client:
                resp = await client.get(url)
                if resp.status_code == 200:
                    data = resp.json()
                    result = data if isinstance(data, list) else data.get("data", [])
                    # Cache successfully fetched data
                    _region_cache[url] = result
                    return result
                elif resp.status_code == 403:
                    # Rate limited or blocked, wait and retry
                    print(f"[RegionService] 403 Forbidden on attempt {attempt+1} for {url}, retrying...")
                    await asyncio.sleep(1.0 * (attempt + 1))
                    continue
                else:
                    print(f"[RegionService] HTTP {resp.status_code} for {url}")
                    return []
        except httpx.RequestError as e:
            print(f"[RegionService] Connection error attempt {attempt+1}/{max_retries} for {url}: {e}")
            await asyncio.sleep(1.0 * (attempt + 1))

    print(f"[RegionService] All {max_retries} attempts failed for {url}")
    return []


class RegionService:
    """Service for handling administrative regions"""

    @staticmethod
    async def validate_region_hierarchy(
        prov_id: str,
        city_id: str,
        dist_id: str,
        vill_id: str
    ):
        """
        Validasi hierarki wilayah ke API Eksternal dan Return Nama Wilayah
        Provinsi -> Kota/Kab -> Kecamatan -> Kelurahan
        Returns: (prov_name, city_name, dist_name, vill_name)
        """
        base = settings.regional_api_url

        def find_name(data_list, target_id):
            for item in data_list:
                if str(item.get("id", "")) == str(target_id):
                    return item.get("name", "")
            return None

        try:
            # 1. Provinces
            prov_list = await _fetch_with_retry(f"{base}/provinces.json")
            prov_name = find_name(prov_list, prov_id)
            if not prov_name:
                if not prov_list:
                    # API is fully down, use fallback
                    return "Provinsi Tidak Diketahui", "Kota Tidak Diketahui", "Kecamatan Tidak Diketahui", "Kelurahan Tidak Diketahui"
                raise HTTPException(400, f"Invalid Province ID: {prov_id}")

            # 2. Regencies
            reg_list = await _fetch_with_retry(f"{base}/regencies/{prov_id}.json")
            city_name = find_name(reg_list, city_id)
            if not city_name:
                if not reg_list:
                    return prov_name, "Kota Tidak Diketahui", "Kecamatan Tidak Diketahui", "Kelurahan Tidak Diketahui"
                raise HTTPException(400, f"Kota ID {city_id} tidak ada di Provinsi {prov_id}")

            # 3. Districts
            dist_list = await _fetch_with_retry(f"{base}/districts/{city_id}.json")
            dist_name = find_name(dist_list, dist_id)
            if not dist_name:
                if not dist_list:
                    return prov_name, city_name, "Kecamatan Tidak Diketahui", "Kelurahan Tidak Diketahui"
                raise HTTPException(400, f"Kecamatan ID {dist_id} tidak ada di Kota {city_id}")

            # 4. Villages
            vill_list = await _fetch_with_retry(f"{base}/villages/{dist_id}.json")
            vill_name = find_name(vill_list, vill_id)
            if not vill_name:
                if not vill_list:
                    return prov_name, city_name, dist_name, "Kelurahan Tidak Diketahui"
                raise HTTPException(400, f"Kelurahan ID {vill_id} tidak ada di Kecamatan {dist_id}")

            return prov_name, city_name, dist_name, vill_name

        except HTTPException:
            raise
        except Exception as e:
            print(f"[RegionService] Unexpected error: {e}. Using fallback.")
            return "Provinsi Tidak Diketahui", "Kota Tidak Diketahui", "Kecamatan Tidak Diketahui", "Kelurahan Tidak Diketahui"

    @staticmethod
    async def get_all_provinces():
        return await _fetch_with_retry(f"{settings.regional_api_url}/provinces.json")

    @staticmethod
    async def get_cities_by_province(prov_id: str):
        return await _fetch_with_retry(f"{settings.regional_api_url}/regencies/{prov_id}.json")

    @staticmethod
    async def get_districts_by_city(city_id: str):
        return await _fetch_with_retry(f"{settings.regional_api_url}/districts/{city_id}.json")

    @staticmethod
    async def get_villages_by_district(dist_id: str):
        return await _fetch_with_retry(f"{settings.regional_api_url}/villages/{dist_id}.json")
