"""
Service for Indonesian administrative region validation and proxy
"""
import httpx
from fastapi import HTTPException
from app.core.config import settings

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
        async with httpx.AsyncClient() as client:
            # 1. Fetch Provinces
            resp = await client.get(f"{settings.regional_api_url}/provinces.json")
            if resp.status_code != 200:
                 raise HTTPException(502, "Failed to fetch provinces from external API")
            
            def find_name(data_list, target_id):
                 for item in data_list:
                      if str(item["id"]) == str(target_id):
                           return item["name"]
                 return None

            # EMSIFA returns flat list directly, or we check if it's wrapped
            data = resp.json()
            prov_list = data if isinstance(data, list) else data.get("data", [])
            prov_name = find_name(prov_list, prov_id)
            if not prov_name:
                 raise HTTPException(400, f"Invalid Province ID: {prov_id}")

            # 2. Fetch Cities (Regencies in EMSIFA)
            resp = await client.get(f"{settings.regional_api_url}/regencies/{prov_id}.json")
            if resp.status_code != 200:
                raise HTTPException(400, "Invalid Province ID for Cities")
            
            data = resp.json()
            regencies = data if isinstance(data, list) else data.get("data", [])
            
            city_name = find_name(regencies, city_id)
            if not city_name:
                raise HTTPException(400, f"Kota ID {city_id} tidak ada di Provinsi {prov_id}")

            # 3. Fetch Districts
            resp = await client.get(f"{settings.regional_api_url}/districts/{city_id}.json")
            if resp.status_code != 200:
                raise HTTPException(400, "Invalid Regency ID for Districts")
            
            data = resp.json()
            districts = data if isinstance(data, list) else data.get("data", [])
            
            dist_name = find_name(districts, dist_id)
            if not dist_name:
                raise HTTPException(400, f"Kecamatan ID {dist_id} tidak ada di Kota {city_id}")

            # 4. Fetch Villages
            resp = await client.get(f"{settings.regional_api_url}/villages/{dist_id}.json")
            if resp.status_code != 200:
                raise HTTPException(400, "Invalid District ID for Villages")
            
            data = resp.json()
            villages = data if isinstance(data, list) else data.get("data", [])
            
            vill_name = find_name(villages, vill_id)
            if not vill_name:
                raise HTTPException(400, f"Kelurahan ID {vill_id} tidak ada di Kecamatan {dist_id}")
                
        return prov_name, city_name, dist_name, vill_name

    @staticmethod
    async def get_all_provinces():
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{settings.regional_api_url}/provinces.json")
            return resp.json()

    @staticmethod
    async def get_cities_by_province(prov_id: str):
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{settings.regional_api_url}/regencies/{prov_id}.json")
            return resp.json()

    @staticmethod
    async def get_districts_by_city(city_id: str):
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{settings.regional_api_url}/districts/{city_id}.json")
            return resp.json()

    @staticmethod
    async def get_villages_by_district(dist_id: str):
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{settings.regional_api_url}/villages/{dist_id}.json")
            return resp.json()
