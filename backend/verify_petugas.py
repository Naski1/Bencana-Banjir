import httpx
import asyncio
import json
import sys

# Force UTF-8 stdout for Windows
sys.stdout.reconfigure(encoding='utf-8')

BASE_URL = "http://localhost:8000/api/v1"

async def run_verification():
    async with httpx.AsyncClient() as client:
        print("\n[START] Verification for Petugas Role & AI Processing...")

        # 1. Login as Admin to check if seed worked
        print("\n[1] Testing Admin Login...")
        try:
            resp = await client.post(f"{BASE_URL}/auth/login", json={
                "phone": "08111111111",
                "password": "admin123"
            })
            if resp.status_code == 200:
                print("[OK] Admin Login Success")
                admin_token = resp.json()["access_token"]
            else:
                print(f"[FAIL] Admin Login Failed: {resp.text}")
                return
        except Exception as e:
             print(f"[FAIL] Connection Error: {e}")
             return

        # 2. Login as Petugas (Seeded user)
        print("\n[2] Testing Petugas Login...")
        try:
            resp = await client.post(f"{BASE_URL}/auth/login", json={
                "phone": "08200000001",
                "password": "petugas123"
            })
            if resp.status_code == 200:
                print("[OK] Petugas Login Success")
                petugas_token = resp.json()["access_token"]
                petugas_id = resp.json()["user_id"]
            else:
                print(f"[FAIL] Petugas Login Failed: {resp.text}")
                return
        except Exception as e:
            print(f"[FAIL] Connection Error: {e}")
            return

        # 3. Test Proxy API (Get Valid IDs)
        print("\n[3] Testing Proxy API & Fetching Valid IDs...")
        
        # Get Province (DKI Jakarta)
        resp = await client.get(f"{BASE_URL}/proxy/provinces")
        if resp.status_code != 200:
            print(f"[FAIL] Proxy Provinces Failed: {resp.text}")
            return
        provinces_data = resp.json()
        provinces = provinces_data.get("data", []) if isinstance(provinces_data, dict) else provinces_data
        
        dki = next((p for p in provinces if "JAKARTA" in p["name"].upper()), None)
        if not dki:
            print("[FAIL] DKI Jakarta not found in proxy response")
            return
        print(f"[OK] Found Province: {dki['name']} (ID: {dki['id']})")

        # Get City (Jakarta Timur)
        resp = await client.get(f"{BASE_URL}/proxy/regencies/{dki['id']}")
        if resp.status_code != 200:
             print(f"[FAIL] Proxy Cities Failed: {resp.status_code} - {resp.text}")
             return
        
        try:
            city_data = resp.json()
        except Exception:
            print(f"[FAIL] JSON Decode Error. Response Text: {resp.text}")
            return
            
        cities = city_data.get("data", []) if isinstance(city_data, dict) else city_data
        jaktim = next((c for c in cities if "TIMUR" in c["name"].upper()), None)
        if not jaktim:
            print("[FAIL] Jakarta Timur not found")
            return
        print(f"[OK] Found City: {jaktim['name']} (ID: {jaktim['id']})")

        # Get District (Jatinegara)
        resp = await client.get(f"{BASE_URL}/proxy/districts/{jaktim['id']}")
        district_data = resp.json()
        districts = district_data.get("data", []) if isinstance(district_data, dict) else district_data
        jatinegara = next((d for d in districts if "JATINEGARA" in d["name"].upper()), None)
        if not jatinegara:
            print("[FAIL] Jatinegara not found")
            return
        print(f"[OK] Found District: {jatinegara['name']} (ID: {jatinegara['id']})")

        # Get Village (Kampung Melayu)
        resp = await client.get(f"{BASE_URL}/proxy/villages/{jatinegara['id']}")
        village_data = resp.json()
        villages = village_data.get("data", []) if isinstance(village_data, dict) else village_data
        kp_melayu = next((v for v in villages if "MELAYU" in v["name"].upper()), None)
        if not kp_melayu:
             # Fallback to first village if Kampung Melayu name varies
             kp_melayu = villages[0]
        print(f"[OK] Found Village: {kp_melayu['name']} (ID: {kp_melayu['id']})")

        # 4. Test Invalid Report (Validation Check)
        print("\n[4] Testing Validation (Invalid Hierarchy)...")
        headers = {"Authorization": f"Bearer {petugas_token}"}
        invalid_data = {
            "location_name": "Test Invalid",
            "province_id": dki["id"],
            "regency_id": jaktim["id"],
            "district_id": jatinegara["id"],
            "village_id": "9999999999", # Invalid Village ID
            "kelurahan": "Desa Konoha",
            "kecamatan": "Jatinegara", 
            "kota": "Jakarta Timur",
            "disaster_type": "flood"
        }
        
        resp = await client.post(f"{BASE_URL}/petugas/field-reports", json=invalid_data, headers=headers)
        if resp.status_code == 400:
            print("[OK] Validation Correctly Rejected Invalid Data")
            print(f"   Error: {resp.json().get('detail')}")
        else:
            print(f"[FAIL] Validation Failed (Should reject but accepted): {resp.status_code}")

        # Construct expected location name based on what we found
        # Format: "Kelurahan, Kecamatan, Kota, Provinsi"
        expected_location = f"{kp_melayu['name']}, {jatinegara['name']}, {jaktim['name']}, {dki['name']}"
        print(f"[DEBUG] Expected Location Name: {expected_location}")

        # 5. Submit Valid Field Report
        print(f"\n[5] Submitting Valid Field Report ({expected_location})...")
        report_data = {
            # location_name is now optional and auto-generated
            "province_id": dki["id"],
            "regency_id": jaktim["id"],
            "district_id": jatinegara["id"],
            "village_id": kp_melayu["id"],
            "disaster_type": "flood",
            "description": "Banjir setinggi 50cm",
            "zone_id": 1, 
            "severity": "moderate"
        }
        
        resp = await client.post(f"{BASE_URL}/petugas/field-reports", json=report_data, headers=headers)
        if resp.status_code == 200:
            print("[OK] Report Submitted Successfully")
            report_id = resp.json()["id"]
        else:
            print(f"[FAIL] Submit Report Failed: {resp.status_code} - {resp.text}")
            return

        # 6. Check AI Summary
        print(f"\n[6] Checking AI Summary Generation...")
        # Give a small delay for async processing if any
        await asyncio.sleep(2)
        
        # URL Encoded location for path parameter
        # e.g. Kampung Melayu, Jatinegara... -> Kampung%20Melayu%2C%20Jatinegara...
        import urllib.parse
        encoded_loc = urllib.parse.quote(expected_location)

        # Use admin token to fetch summary if needed, or public endpoint
        # Endpoint: /api/v1/ai-summaries/{location}
        resp = await client.get(f"{BASE_URL}/ai-summaries/{encoded_loc}", headers={"Authorization": f"Bearer {admin_token}"})
        if resp.status_code == 200:
            summary = resp.json()
            print("[OK] AI Summary Found!")
            print(f"   Risk Level: {summary.get('risk_level')}/5")
            print(f"   Status: {summary.get('current_status')}")
            
        else:
            print(f"[FAIL] AI Summary Not Found: {resp.status_code} - {resp.text}")

        # 7. Chatbot
        print(f"\n[7] Testing Chatbot Location Query...")
        chat_query = {
            "message": f"Bagaimana kondisi di {expected_location}?"
        }
        # Endpoint: /api/v1/chatbot/message
        resp = await client.post(f"{BASE_URL}/chatbot/message", json=chat_query)
        if resp.status_code == 200:
            chat_resp = resp.json()
            # Response model is ChatResponse, field is 'response'
            reply = chat_resp.get("response", "")
            print("[OK] Chatbot Responded")
            
            # Check keywords
            if "banjir" in reply.lower() or "50cm" in reply.lower() or expected_location.lower() in reply.lower():
                print("[OK] Chatbot used the new data!")
            else:
                print(f"[WARN] Chatbot reply might be generic: {reply}")
        else:
             print(f"[FAIL] Chatbot Failed: {resp.text}")

        # 7b. Test Broad Location Query (Province Level)
        print(f"\n[7b] Testing Chatbot Broad Location Query (Province: Dki Jakarta)...")
        broad_query = {
            "message": "Bagaimana kondisi di Dki Jakarta?"
        }
        resp = await client.post(f"{BASE_URL}/chatbot/message", json=broad_query)
        if resp.status_code == 200:
            chat_resp = resp.json()
            reply = chat_resp.get("response", "")
            if "banjir" in reply.lower() or "siaga" in reply.lower(): # Check if it picked up the report
                 print("[OK] Chatbot answered broad query correctly!")
            else:
                 print(f"[WARN] Chatbot broad query reply generic: {reply}")
        else:
             print(f"[FAIL] Chatbot Broad Query Failed: {resp.text}")

        # 8. Cleanup (Delete Report)
        print("\n[8] Cleaning up...")
        if 'report_id' in locals():
            resp = await client.delete(f"{BASE_URL}/field-reports/{report_id}", headers=headers)
            if resp.status_code == 200:
                 print("[OK] Test Report Deleted")
            else:
                 print(f"[WARN] Failed to delete report: {resp.text}")

if __name__ == "__main__":
    asyncio.run(run_verification())
