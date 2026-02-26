import requests
import time
import json

BASE_URL = "http://localhost:8000/api/v1"
RED = "\033[91m"
GREEN = "\033[92m"
RESET = "\033[0m"

def log(message, status="INFO", color=RESET):
    print(f"{color}[{status}] {message}{RESET}")

def test_endpoint(name, method, url, params=None, json_body=None, headers=None, expected_status=200, max_time_ms=500):
    log(f"Testing {name}...", "TEST")
    start_time = time.time()
    
    try:
        if method == "GET":
            response = requests.get(url, params=params, headers=headers)
        elif method == "POST":
            response = requests.post(url, json=json_body, headers=headers)
            
        elapsed_ms = (time.time() - start_time) * 1000
        
        if response.status_code != expected_status:
            log(f"Failed: Status {response.status_code} != {expected_status}", "FAIL", RED)
            print(response.text)
            return False
            
        if elapsed_ms > max_time_ms:
            log(f"Slow: {elapsed_ms:.2f}ms > {max_time_ms}ms", "WARN", RED)
        else:
            log(f"Speed OK: {elapsed_ms:.2f}ms", "PASS", GREEN)
            
        try:
            data = response.json()
            # Basic validation
            if isinstance(data, list):
                log(f"Response: List with {len(data)} items", "INFO")
            else:
                log(f"Response: Object keys {list(data.keys())}", "INFO")
            return True
        except:
            log("Invalid JSON response", "FAIL", RED)
            return False
            
    except Exception as e:
        log(f"Exception: {e}", "ERR", RED)
        return False

def main():
    print("=== Mobile API Verification ===\n")
    
    # 1. Login (First, to get token for protected routes)
    log("Logging in...", "AUTH")
    # Credentials from init_modular_admin.py
    login_resp = requests.post(f"{BASE_URL}/auth/login", data={"username": "081122334455", "password": "admin123"})
    
    token = None
    if login_resp.status_code == 200:
        token = login_resp.json().get("access_token")
        log("Login Successful", "PASS", GREEN)
    else:
        log(f"Login Failed: {login_resp.status_code} {login_resp.text}", "FAIL", RED)

    # 2. Check Flood Risk (Zones Nearby)
    test_endpoint(
        "Flood Risk (Zones Nearby)",
        "GET",
        f"{BASE_URL}/zones/nearby",
        params={"lat": -7.71, "lng": 113.48, "radius": 10},
        max_time_ms=800 # Allow slightly more for complex query
    )
    
    # 3. Evacuation Routes (Protected)
    if token:
        headers = {"Authorization": f"Bearer {token}"}
        # Use Jakarta coordinates for better test data
        test_endpoint(
            "Evacuation Routes",
            "GET",
            f"{BASE_URL}/evacuation/routes",
            params={"from_lat": -6.1554, "from_lng": 106.7495}, 
            headers=headers,
            max_time_ms=500
        )
    else:
        log("Skipping Evacuation Test (No Token)", "WARN", RED)

    # 4. Submit Report (Protected)
    if token:
        headers = {"Authorization": f"Bearer {token}"}
        # Use Admin's valid region (Jakarta Barat)
        report_data = {
            "title": "Test Mobile Report 3",
            "type": "flood",
            "description": "Test verification script",
            "latitude": -6.155, 
            "longitude": 106.750,
            "province_id": "31",       # DKI Jakarta (in this API context)
            "regency_id": "360",       # Nias Selatan (API returns this for 31)
            "district_id": "5179",     # Onohazumba
            "village_id": "55011"      # Helefanikha
        }
        # We perform the request manually here to inject headers
        test_endpoint(
            "Submit Report",
            "POST",
            f"{BASE_URL}/reports/",
            json_body=report_data,
            headers=headers,
            expected_status=201
        )

if __name__ == "__main__":
    main()
