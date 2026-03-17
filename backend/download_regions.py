"""
Download all Indonesian region data from EMSIFA API and save locally as JSON files.
This script downloads provinces, regencies, districts, and villages data
so the app can serve them locally without relying on the external API.
"""
import os
import json
import time
import urllib.request

BASE_URL = "https://www.emsifa.com/api-wilayah-indonesia/api"
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "app", "data", "regions")
HEADERS = {"User-Agent": "AplikasiBencanaBanjir/1.0"}

def fetch_json(url):
    """Fetch JSON from URL with retries"""
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode())
        except Exception as e:
            print(f"  Retry {attempt+1}/3 for {url}: {e}")
            time.sleep(2)
    return []

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    # 1. Download provinces
    print("Downloading provinces...")
    provinces = fetch_json(f"{BASE_URL}/provinces.json")
    with open(os.path.join(OUTPUT_DIR, "provinces.json"), "w", encoding="utf-8") as f:
        json.dump(provinces, f, ensure_ascii=False)
    print(f"  -> {len(provinces)} provinces saved")
    
    # 2. Download regencies for each province
    for prov in provinces:
        pid = prov["id"]
        print(f"Downloading regencies for {prov['name']} ({pid})...")
        regencies = fetch_json(f"{BASE_URL}/regencies/{pid}.json")
        with open(os.path.join(OUTPUT_DIR, f"regencies_{pid}.json"), "w", encoding="utf-8") as f:
            json.dump(regencies, f, ensure_ascii=False)
        print(f"  -> {len(regencies)} regencies")
        
        # 3. Download districts for each regency
        for reg in regencies:
            rid = reg["id"]
            print(f"  Downloading districts for {reg['name']} ({rid})...")
            districts = fetch_json(f"{BASE_URL}/districts/{rid}.json")
            with open(os.path.join(OUTPUT_DIR, f"districts_{rid}.json"), "w", encoding="utf-8") as f:
                json.dump(districts, f, ensure_ascii=False)
            
            # 4. Download villages for each district
            for dist in districts:
                did = dist["id"]
                villages = fetch_json(f"{BASE_URL}/villages/{did}.json")
                with open(os.path.join(OUTPUT_DIR, f"villages_{did}.json"), "w", encoding="utf-8") as f:
                    json.dump(villages, f, ensure_ascii=False)
            
            time.sleep(0.1)  # Be nice to the API
    
    print("\n✅ All region data downloaded successfully!")

if __name__ == "__main__":
    main()
