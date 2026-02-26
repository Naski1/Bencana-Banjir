import requests

BASE_URL = "https://api-regional-indonesia.vercel.app/api"

def get_cities(prov_id):
    print(f"Fetching cities for Province {prov_id}...")
    try:
        resp = requests.get(f"{BASE_URL}/cities/{prov_id}")
        data = resp.json()
        # Handle if data is list or dict with 'data' key
        items = data.get("data", []) if isinstance(data, dict) else data
        print(f"Found {len(items)} cities.")
        if items:
            print(f"Sample: {items[0]}")
        return items
    except Exception as e:
        print(f"Error: {e}")
        return []

def get_districts(city_id):
    print(f"Fetching districts for City {city_id}...")
    try:
        resp = requests.get(f"{BASE_URL}/districts/{city_id}")
        data = resp.json()
        items = data.get("data", []) if isinstance(data, dict) else data
        print(f"Found {len(items)} districts.")
        if items:
            print(f"Sample: {items[0]}")
        return items
    except Exception as e:
        print(f"Error: {e}")
        return []

def get_villages(dist_id):
    print(f"Fetching villages for District {dist_id}...")
    try:
        resp = requests.get(f"{BASE_URL}/villages/{dist_id}")
        data = resp.json()
        items = data.get("data", []) if isinstance(data, dict) else data
        print(f"Found {len(items)} villages.")
        if items:
            print(f"Sample: {items[0]}")
        return items
    except Exception as e:
        print(f"Error: {e}")
        return []

if __name__ == "__main__":
    # Check Province 31 (DKI Jakarta)
    cities = get_cities("31")
    if cities:
        city = cities[0] # Pick first city
        districts = get_districts(city['id'])
        if districts:
            dist = districts[0] # Pick first district
            villages = get_villages(dist['id'])
            if villages:
                vill = villages[0]
                print(f"\nVALID COMBO:")
                print(f"Prov: 31")
                print(f"City: {city['id']} ({city['name']})")
                print(f"Dist: {dist['id']} ({dist['name']})")
                print(f"Vill: {vill['id']} ({vill['name']})")
