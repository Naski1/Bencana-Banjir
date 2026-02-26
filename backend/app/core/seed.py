from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import async_session_maker
from app.models.zone import DisasterZone
from app.models.shelter import Shelter
from app.models.river import River, RiverStatus
from seed_data import SEED_ZONES, SEED_SHELTERS
import logging

logger = logging.getLogger(__name__)

async def seed_database():
    """
    Seed initial data if tables are empty.
    """
    async with async_session_maker() as db:
        print("DEBUG: Starting seed_database check...")
        try:
            # Seed Zones
            result = await db.execute(select(DisasterZone))
            zones = result.scalars().all()
            
            if not zones:
                logger.info("Seeding Disaster Zones...")
                new_zones = []
                for z in SEED_ZONES:
                    # Map fields from seed_data to model
                    new_zone = DisasterZone(
                        name=z["name"],
                        description=z["description"],
                        disaster_type=z["disaster_type"],
                        risk_level=z["risk_level"],
                        lat=z["lat"],
                        lng=z["lng"],
                        kelurahan=z.get("kelurahan"),
                        kecamatan=z.get("kecamatan"),
                        kota=z.get("kota"),
                        geometry=f"POLYGON(({z['lng']} {z['lat']}, {z['lng']+0.001} {z['lat']}, {z['lng']+0.001} {z['lat']+0.001}, {z['lng']} {z['lat']+0.001}, {z['lng']} {z['lat']}))", # Dummy polygon for now
                        is_active=True
                    )
                    new_zones.append(new_zone)
                
                db.add_all(new_zones)
                await db.commit()
                print(f"DEBUG: Seeded {len(new_zones)} zones.")
                logger.info(f"Seeded {len(new_zones)} zones.")
            else:
                print(f"DEBUG: Zones found ({len(zones)}), skipping seed.")
            
            # Seed Shelters
            result = await db.execute(select(Shelter))
            shelters = result.scalars().all()
            
            if not shelters:
                logger.info("Seeding Shelters...")
                new_shelters = []
                for s in SEED_SHELTERS:
                    new_shelter = Shelter(
                        name=s["name"],
                        address=s["address"],
                        lat=s["lat"],
                        lng=s["lng"],
                        capacity=s["capacity"],
                        current_occupancy=s["current_occupancy"],
                        type=s["type"],
                        facilities=s["facilities"],
                        contact=s["contact"],
                        is_open=s["is_open"]
                    )
                    new_shelters.append(new_shelter)
                    
                db.add_all(new_shelters)
                await db.commit()
                print(f"DEBUG: Seeded {len(new_shelters)} shelters.")
                logger.info(f"Seeded {len(new_shelters)} shelters.")
            else:
                print(f"DEBUG: Shelters found ({len(shelters)}), skipping seed.")
            
            # Seed Rivers
            result = await db.execute(select(River))
            rivers = result.scalars().all()
            
            if not rivers:
                logger.info("Seeding Rivers...")
                kraksaan_path = [
                    [-7.7801, 113.4100],
                    [-7.7750, 113.4150],
                    [-7.7700, 113.4200],
                    [-7.7650, 113.4220],
                    [-7.7600, 113.4250],
                    [-7.7550, 113.4300],
                    [-7.7500, 113.4320],
                    [-7.7450, 113.4350]
                ]
                
                thresholds = {
                    "waspada": 1.5,
                    "siaga": 2.5,
                    "awas": 4.0
                }
                
                actions = {
                    "normal": "Lakukan pemantauan berkala setiap 6 jam.",
                    "waspada": "Tingkatkan frekuensi pantauan menjadi 2 jam sekali. Siapkan peralatan evakuasi ringan.",
                    "siaga": "Bunyikan sirine peringatan dini. Evakuasi kelompok rentan (lansia, anak-anak) ke titik kumpul Balai Desa.",
                    "awas": "EVAKUASI TOTAL. Kerahkan perahu karet. Putus aliran listrik di area terdampak."
                }
                
                new_river = River(
                    name="Sungai Kraksaan",
                    description="Sungai utama yang melintasi pusat kota Kraksaan.",
                    path_coordinates=kraksaan_path,
                    status=RiverStatus.NORMAL,
                    current_level=0.5,
                    thresholds=thresholds,
                    recommended_actions=actions,
                    affected_zones=["Kraksaan Wetan", "Patokan", "Sidomukti"]
                )
                
                db.add(new_river)
                await db.commit()
                print(f"DEBUG: Seeded Sungai Kraksaan.")
                logger.info(f"Seeded Sungai Kraksaan.")
            else:
                print(f"DEBUG: Rivers found ({len(rivers)}), skipping seed.")

        except Exception as e:
            logger.error(f"Error seeding database: {e}")
            await db.rollback()
