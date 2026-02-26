
import asyncio
import httpx

BASE_URL = "http://127.0.0.1:8000/api/v1"

async def test_flow():
    async with httpx.AsyncClient() as client:
        # 1. Login
        print("Logging in...")
        try:
            response = await client.post(
                f"{BASE_URL}/auth/login",
                data={
                    "username": "081299999999",
                    "password": "petugas123"
                }
            )
            print(f"Login Status: {response.status_code}")
            if response.status_code != 200:
                print(f"Login Failed: {response.text}")
                return

            token = response.json()["access_token"]
            print("Login successful. Token obtained.")
            
            # 1.5 Fetch Rivers
            print("\nFetching Rivers...")
            r_resp = await client.get(f"{BASE_URL}/rivers/")
            print(f"Rivers: {r_resp.text}")

        except Exception as e:
            print(f"Login error: {e}")
            return

        # 2. Create Zone
        print("\nCreating Zone...")
        headers = {"Authorization": f"Bearer {token}"}
        zone_data = {
            "name": "Test Zone Auto River",
            "description": "Testing river association",
            "disaster_type": "flood",
            "risk_level": 3,
            "center_lat": -7.75, # Near Sungai Kraksaan
            "center_lng": 113.42
        }
        
        try:
            response = await client.post(
                f"{BASE_URL}/zones/",
                json=zone_data,
                headers=headers
            )
            print(f"Create Zone Status: {response.status_code}")
            print(f"Response: {response.text}")
        except Exception as e:
            print(f"Create Zone error: {e}")

if __name__ == "__main__":
    asyncio.run(test_flow())
