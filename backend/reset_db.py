import asyncio
import sys
import os

# Add current directory to path
sys.path.append(os.getcwd())

from app.core.database import engine, Base, init_db
from app.core.seed import seed_database
from init_modular_admin import create_admin

# Import all models to register them with Base.metadata
import app.models.user
import app.models.zone
import app.models.report
import app.models.alert
import app.models.shelter
import app.models.field_report
import app.models.ai_summary

async def reset():
    print("Dropping all tables...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    
    print("Creating tables...")
    await init_db()
    
    print("Seeding database...")
    await seed_database()
    
    print("Creating admin...")
    # create_admin inside init_modular_admin checks for existing user, which is fine
    await create_admin()
    
    print("Database reset complete!")

if __name__ == "__main__":
    # Windows SelectorEventLoop policy fix if needed, but usually fine for scripts
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        
    asyncio.run(reset())
