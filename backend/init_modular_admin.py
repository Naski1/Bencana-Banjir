"""
Initialize an Admin user for the modular application
"""
import asyncio
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import async_session_maker, init_db
from app.models.user import User
from app.core.security import get_password_hash

async def create_admin():
    # Ensure tables exist
    await init_db()
    
    async with async_session_maker() as db:
        # Check if admin already exists
        result = await db.execute(select(User).where(User.phone == "081122334455"))
        admin = result.scalar_one_or_none()
        
        if not admin:
            print("Creating Admin user...")
            admin = User(
                phone="081122334455",
                full_name="Super Admin",
                password_hash=get_password_hash("admin123"),
                role="admin",
                is_active=True,
                # Minimal regional data for admin
                province_id="31", # DKI
                regency_id="3173", # Jakarta Barat
                district_id="3173010", # Cengkareng
                village_id="3173010001", # Kedaung Kali Angke
                province_name="DKI JAKARTA",
                regency_name="KOTA ADM. JAKARTA BARAT",
                district_name="CENGKARENG",
                village_name="KEDAUNG KALI ANGKE",
                full_address="Kedaung Kali Angke, Cengkareng, KOTA ADM. JAKARTA BARAT, DKI JAKARTA"
            )
            db.add(admin)
            await db.commit()
            print("Successfully created admin: 081122334455 / admin123")
        else:
            print("Admin user already exists.")

if __name__ == "__main__":
    asyncio.run(create_admin())
