import asyncio
import sys
import os

# Add current directory to path
sys.path.append(os.getcwd())

from app.core.database import async_session_maker, init_db
from app.models.user import User
from app.models.zone import DisasterZone
from app.models.river import River
from app.models.report import Report
from app.models.alert import Alert
from app.models.shelter import Shelter
from app.models.field_report import FieldReport
from app.models.ai_summary import AISummary
from app.core.security import get_password_hash
from sqlalchemy import select

async def create_petugas():
    await init_db()
    
    async with async_session_maker() as db:
        # Check if petugas exists
        result = await db.execute(select(User).where(User.phone == "081299999999"))
        petugas = result.scalar_one_or_none()
        
        if not petugas:
            print("Creating Petugas user...")
            petugas = User(
                phone="081299999999",
                full_name="Budi Santoso (Petugas)",
                password_hash=get_password_hash("petugas123"),
                role="petugas",
                is_active=True,
                # Location: Jakarta Barat, Cengkareng, Kedaung Kali Angke (Same as Admin)
                province_id="31", 
                regency_id="3173", 
                district_id="3173010", 
                village_id="3173010001", 
                province_name="DKI JAKARTA",
                regency_name="KOTA ADM. JAKARTA BARAT",
                district_name="CENGKARENG",
                village_name="KEDAUNG KALI ANGKE",
                full_address="Kedaung Kali Angke, Cengkareng, KOTA ADM. JAKARTA BARAT, DKI JAKARTA"
            )
            db.add(petugas)
            await db.commit()
            print("Successfully created Petugas: 081299999999 / petugas123")
        else:
            print("Petugas user already exists.")

if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(create_petugas())
