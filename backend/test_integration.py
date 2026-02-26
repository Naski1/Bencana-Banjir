import requests
import json
import sys

# Force UTF-8 encoding for stdout (though we use ASCII now to be safe)
sys.stdout.reconfigure(encoding='utf-8')

BASE_URL = "http://localhost:8000/api/v1"

def test_weather():
    print("Testing Weather API...")
    try:
        response = requests.get(f"{BASE_URL}/weather/forecast")
        if response.status_code == 200:
            data = response.json()
            loc = data.get('lokasi', {})
            print(f"[OK] Weather Success: {loc.get('kecamatan')}, {loc.get('kota')}")
            # Verify coordinates if available or location name
            if "Probolinggo" in str(loc) or "Paiton" in str(loc):
                 print("  > Verified location is Probolinggo area.")
        else:
            print(f"[FAIL] Weather Failed: {response.status_code} - {response.text}")
    except Exception as e:
        print(f"[ERR] Weather Error: {e}")

def test_zones():
    print("\nTesting Zones API (Paiton Coordinates)...")
    # Paiton Coordinates
    lat, lng = -7.71, 113.48
    try:
        response = requests.get(f"{BASE_URL}/zones/nearby", params={"lat": lat, "lng": lng, "radius": 50})
        if response.status_code == 200:
            zones = response.json()
            print(f"[OK] Zones Success: Found {len(zones)} zones")
            for z in zones:
                source = z.get('sensor_data', {}).get('source', 'DB')
                print(f"  - [{z['id']}] {z['name']} ({z['risk_level']}) - Source: {source}")
        else:
            print(f"[FAIL] Zones Failed: {response.status_code} - {response.text}")
    except Exception as e:
        print(f"[ERR] Zones Error: {e}")

if __name__ == "__main__":
    test_weather()
    test_zones()
