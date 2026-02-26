import asyncio
from sqlalchemy import select, func
from app.core.database import async_session_maker
from app.models.zone import DisasterZone
from app.models.shelter import Shelter

async def check():
    async with async_session_maker() as db:
        result = await db.execute(select(func.count()).select_from(DisasterZone))
        zones_count = result.scalar()
        print(f"Zones: {zones_count}")
        
        result = await db.execute(select(func.count()).select_from(Shelter))
        shelters_count = result.scalar()
        print(f"Shelters: {shelters_count}")

if __name__ == "__main__":
    asyncio.run(check())
