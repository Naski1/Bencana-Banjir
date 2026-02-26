from sqlalchemy.orm import Session
from app.models.river import River, RiverStatus

def seed_rivers(db: Session):
    print("Seeding rivers...")
    
    # Sungai Kraksaan Path (Dummy coordinates following a river-like path around Kraksaan)
    # Approx coords: -7.76, 113.43 region
    kraksaan_path = [
        [-7.7801, 113.4100],
        [-7.7750, 113.4150],
        [-7.7700, 113.4200],
        [-7.7650, 113.4220],
        [-7.7600, 113.4250],
        [-7.7550, 113.4300], # Near city center
        [-7.7500, 113.4320],
        [-7.7450, 113.4350]  # Towards sea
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
    
    existing = db.query(River).filter(River.name == "Sungai Kraksaan").first()
    if not existing:
        river = River(
            name="Sungai Kraksaan",
            description="Sungai utama yang melintasi pusat kota Kraksaan.",
            path_coordinates=kraksaan_path,
            status=RiverStatus.NORMAL,
            current_level=0.5,
            thresholds=thresholds,
            recommended_actions=actions,
            affected_zones=["Kraksaan Wetan", "Patokan", "Sidomukti"]
        )
        db.add(river)
        db.commit()
        print("Created Sungai Kraksaan")
    else:
        print("Sungai Kraksaan already exists")

