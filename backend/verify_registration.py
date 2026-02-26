import httpx
import asyncio
import json

BASE_URL = "http://localhost:8000"

async def verify_registration():
    print("\n[START] Verification for Registration System & Role Control...\n")
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        def extract_data(resp_json):
            if isinstance(resp_json, dict) and "data" in resp_json:
                return resp_json["data"]
            return resp_json

        # 1. Fetch Region IDs via Proxy for registration
        print("[1] Fetching valid Region IDs via Proxy...")
        resp = await client.get(f"{BASE_URL}/api/v1/proxy/provinces")
        provinces = extract_data(resp.json())
        dki = next((p for p in provinces if "DKI" in p["name"].upper()), provinces[0])
        
        resp = await client.get(f"{BASE_URL}/api/v1/proxy/cities/{dki['id']}")
        cities = extract_data(resp.json())
        jaktim = next((c for c in cities if "TIMUR" in c["name"].upper()), cities[0])
        
        resp = await client.get(f"{BASE_URL}/api/v1/proxy/districts/{jaktim['id']}")
        districts = extract_data(resp.json())
        koja = next((d for d in districts if "KOJA" in d["name"].upper()), districts[0])
        
        resp = await client.get(f"{BASE_URL}/api/v1/proxy/villages/{koja['id']}")
        villages = extract_data(resp.json())
        tugu = next((v for v in villages if "TUGU" in v["name"].upper() or "KAMPUNG" in v["name"].upper()), villages[0])
        
        print(f"[OK] Found IDs - Prov: {dki['id']} ({dki['name']}), City: {jaktim['id']} ({jaktim['name']}), Dist: {koja['id']} ({koja['name']}), Vill: {tugu['id']} ({tugu['name']})")

        # 2. Register New User
        print("\n[2] Registering New User (Budi Santoso)...")
        reg_data = {
            "phone": "08123456789",
            "password": "secure123",
            "full_name": "Budi Santoso",
            "province_id": dki["id"],
            "regency_id": jaktim["id"],
            "district_id": koja["id"],
            "village_id": tugu["id"]
        }
        resp = await client.post(f"{BASE_URL}/api/v1/auth/register", json=reg_data)
        if resp.status_code == 200:
            user = resp.json()
            print(f"[OK] User Registered: {user['full_name']} (Role: {user['role']})")
            print(f"     Address: {user['full_address']}")
            user_id = user["id"]
        else:
            print(f"[FAIL] Registration failed: {resp.text}")
            return

        # 3. Login as Admin
        print("\n[3] Logging in as Admin to promote user...")
        login_data = {"phone": "08111111111", "password": "admin123"}
        resp = await client.post(f"{BASE_URL}/api/v1/auth/login", json=login_data)
        admin_token = resp.json()["access_token"]
        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        print("[OK] Admin Logged In")

        # 4. Promote User to Petugas
        print(f"\n[4] Promoting User {user_id} to Petugas...")
        promote_data = {
            "role": "petugas",
            "assigned_zone_id": 1
        }
        resp = await client.put(f"{BASE_URL}/api/v1/admin/users/{user_id}/promote", 
                               json=promote_data, headers=admin_headers)
        if resp.status_code == 200:
            print(f"[OK] {resp.json()['message']}")
        else:
            print(f"[FAIL] Promotion failed: {resp.text}")

        # 5. Verify User Profile (Me)
        print("\n[5] Logging in as Budi to verify new role...")
        login_data = {"phone": "08123456789", "password": "secure123"}
        resp = await client.post(f"{BASE_URL}/api/v1/auth/login", json=login_data)
        user_token = resp.json()["access_token"]
        user_headers = {"Authorization": f"Bearer {user_token}"}
        
        resp = await client.get(f"{BASE_URL}/api/v1/auth/me", headers=user_headers)
        me = resp.json()
        print(f"[OK] My Profile - Name: {me['full_name']}, Role: {me['role']}, Address: {me['full_address']}")
        if me["role"] == "petugas":
            print("[SUCCESS] Role correctly updated to Petugas!")
        else:
            print(f"[FAIL] Role is still {me['role']}")

        # 6. Admin List Users by Region
        print(f"\n[6] Admin filtering users by Province ID: {dki['id']}")
        resp = await client.get(f"{BASE_URL}/api/v1/admin/users?province_id={dki['id']}", headers=admin_headers)
        users = resp.json()
        print(f"[OK] Found {len(users)} users in province")
        for u in users:
            print(f"     - {u['full_name']} ({u['role']}): {u['village_name']}")

        # 7. Check Petugas Coverage
        print("\n[7] Checking Petugas Coverage Statistics...")
        resp = await client.get(f"{BASE_URL}/api/v1/admin/petugas/by-region", headers=admin_headers)
        coverage = resp.json()
        print(f"[OK] Coverage Data: {json.dumps(coverage, indent=2)}")

if __name__ == "__main__":
    asyncio.run(verify_registration())
