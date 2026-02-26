"""
🚀 Disaster Preparedness API Server
Dengan data REAL-TIME dari BMKG dan PetaBencana.id + SQLite Database
+ Sistem Petugas Lapangan + AI Pre-Processing

Jalankan: python test_server.py
Docs: http://localhost:8000/docs
"""
import sys
import os
import json
import asyncio
import hashlib
import hashlib
import secrets
import httpx
import aiosqlite
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from math import radians, sin, cos, sqrt, atan2

from fastapi import FastAPI, Query, HTTPException, status, Depends, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from jose import JWTError, jwt
from passlib.context import CryptContext

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from seed_data import SEED_ZONES, SEED_SHELTERS

# Lazy import services to avoid issues if httpx not available yet
try:
    from app.services.bmkg_service import (
        fetch_latest_earthquake,
        fetch_recent_earthquakes,
        fetch_felt_earthquakes,
        fetch_weather_forecast,
    )
    from app.services.petabencana_service import (
        fetch_flood_data,
        fetch_recent_reports,
        convert_flood_to_alerts,
    )
    SERVICES_AVAILABLE = True
except ImportError:
    SERVICES_AVAILABLE = False
    print("⚠️ Services not available, running with seed data only")


# ============================================================
# DATABASE SETUP (SQLite)
# ============================================================

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "disaster.db")


async def init_database():
    """Initialize SQLite database and create tables"""
    async with aiosqlite.connect(DB_PATH) as db:
        # DROP TABLES (Force Schema Update - Uncomment if needed)
        await db.execute("DROP TABLE IF EXISTS users")
        # await db.execute("DROP TABLE IF EXISTS field_reports")
        # await db.execute("DROP TABLE IF EXISTS ai_summaries")
        
        # Table: zones (zona rawan bencana)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS zones (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT,
                disaster_type TEXT NOT NULL,
                risk_level INTEGER NOT NULL DEFAULT 1,
                lat REAL NOT NULL,
                lng REAL NOT NULL,
                kelurahan TEXT,
                kecamatan TEXT,
                kota TEXT,
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now'))
            )
        """)

        # Table: shelters (posko evakuasi)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS shelters (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                address TEXT,
                lat REAL NOT NULL,
                lng REAL NOT NULL,
                capacity INTEGER DEFAULT 100,
                current_occupancy INTEGER DEFAULT 0,
                type TEXT DEFAULT 'community_center',
                facilities TEXT DEFAULT '[]',
                contact TEXT,
                is_open INTEGER DEFAULT 1,
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)

        # Table: alerts_cache (cache peringatan dari API)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS alerts_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                identifier TEXT UNIQUE,
                severity TEXT,
                urgency TEXT,
                headline TEXT,
                description TEXT,
                event_type TEXT,
                source TEXT,
                sent_at TEXT,
                raw_data TEXT,
                fetched_at TEXT DEFAULT (datetime('now'))
            )
        """)

        # Table: weather_cache
        await db.execute("""
            CREATE TABLE IF NOT EXISTS weather_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                adm4_code TEXT,
                data TEXT,
                fetched_at TEXT DEFAULT (datetime('now'))
            )
        """)

        # Table: earthquake_cache
        await db.execute("""
            CREATE TABLE IF NOT EXISTS earthquake_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT,
                data TEXT,
                fetched_at TEXT DEFAULT (datetime('now'))
            )
        """)

        # Table: users (dengan sistem role & wilayah)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                phone TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name TEXT,
                role TEXT DEFAULT 'user',
                assigned_zone_id INTEGER,
                
                -- Wilayah (User Registration)
                province_id TEXT,
                regency_id TEXT,
                district_id TEXT,
                village_id TEXT,
                
                -- Enriched (Auto-fill dari API)
                province_name TEXT,
                regency_name TEXT,
                district_name TEXT,
                village_name TEXT,
                full_address TEXT,
                
                is_active INTEGER DEFAULT 1,
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (assigned_zone_id) REFERENCES zones(id)
            )
        """)

        # Table: field_reports (laporan petugas lapangan)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS field_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                petugas_id INTEGER NOT NULL,
                zone_id INTEGER,
                province_id TEXT,
                regency_id TEXT,
                district_id TEXT,
                village_id TEXT,
                location_name TEXT NOT NULL,
                kelurahan TEXT,
                kecamatan TEXT,
                kota TEXT,
                lat REAL,
                lng REAL,
                disaster_type TEXT NOT NULL,
                severity TEXT DEFAULT 'moderate',
                water_level_cm INTEGER,
                affected_people INTEGER,
                road_accessible INTEGER DEFAULT 1,
                needs_evacuation INTEGER DEFAULT 0,
                description TEXT,
                photo_url TEXT,
                status TEXT DEFAULT 'active',
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (petugas_id) REFERENCES users(id)
            )
        """)

        # Table: ai_summaries (ringkasan AI per lokasi — pre-processed)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ai_summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                location_name TEXT NOT NULL UNIQUE,
                zone_id INTEGER,
                kelurahan TEXT,
                kecamatan TEXT,
                kota TEXT,
                summary_text TEXT NOT NULL,
                risk_level INTEGER DEFAULT 1,
                current_status TEXT,
                key_findings TEXT DEFAULT '[]',
                recommendations TEXT DEFAULT '[]',
                total_reports INTEGER DEFAULT 0,
                last_report_at TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                updated_at TEXT DEFAULT (datetime('now'))
            )
        """)

        await db.commit()
        print("[OK] Database tables created (termasuk users, field_reports, ai_summaries)")


async def seed_database():
    """Insert seed data if tables are empty"""
    async with aiosqlite.connect(DB_PATH) as db:
        # Check if zones already seeded
        cursor = await db.execute("SELECT COUNT(*) FROM zones")
        count = (await cursor.fetchone())[0]

        if count == 0:
            for zone in SEED_ZONES:
                await db.execute(
                    """INSERT INTO zones (name, description, disaster_type, risk_level,
                       lat, lng, kelurahan, kecamatan, kota)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (zone["name"], zone["description"], zone["disaster_type"],
                     zone["risk_level"], zone["lat"], zone["lng"],
                     zone.get("kelurahan"), zone.get("kecamatan"), zone.get("kota"))
                )
            print(f"[OK] Seeded {len(SEED_ZONES)} disaster zones")

        # Check if shelters already seeded
        cursor = await db.execute("SELECT COUNT(*) FROM shelters")
        count = (await cursor.fetchone())[0]

        if count == 0:
            for shelter in SEED_SHELTERS:
                await db.execute(
                    """INSERT INTO shelters (name, address, lat, lng, capacity,
                       current_occupancy, type, facilities, contact, is_open)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (shelter["name"], shelter["address"], shelter["lat"],
                     shelter["lng"], shelter["capacity"], shelter["current_occupancy"],
                     shelter["type"], json.dumps(shelter["facilities"]),
                     shelter.get("contact"), 1 if shelter["is_open"] else 0)
                )
            print(f"[OK] Seeded {len(SEED_SHELTERS)} shelters")

        await db.commit()


# ============================================================
# PYDANTIC SCHEMAS
# ============================================================

class HealthResponse(BaseModel):
    status: str
    version: str
    timestamp: str
    database: str
    data_sources: List[str]


class ZoneResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    disaster_type: str
    risk_level: int
    lat: float
    lng: float
    kelurahan: Optional[str] = None
    kecamatan: Optional[str] = None
    kota: Optional[str] = None
    distance_km: Optional[float] = None


class ShelterResponse(BaseModel):
    id: int
    name: str
    address: Optional[str] = None
    lat: float
    lng: float
    capacity: int
    current_occupancy: int
    type: str
    facilities: List[str] = []
    contact: Optional[str] = None
    distance_km: Optional[float] = None
    is_open: bool = True


class AlertResponse(BaseModel):
    id: int
    identifier: str
    severity: str
    urgency: Optional[str] = None
    headline: str
    description: str
    event_type: str
    source: str
    sent_at: Optional[str] = None


class ChatMessage(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)


class ChatResponse(BaseModel):
    response: str
    intent: str
    confidence: float
    suggestions: List[str] = []
    timestamp: datetime


# --- Auth Schemas ---
class UserRegister(BaseModel):
    phone: str = Field(..., min_length=10, max_length=20)
    password: str = Field(..., min_length=6, max_length=100)
    full_name: Optional[str] = None
    # Role is forced to 'user' in logic, but we keep field for compat or explicit 'user' input
    role: Optional[str] = "user" 
    
    # Region Fields (Required for new registration)
    province_id: str
    regency_id: str
    district_id: str
    village_id: str


class UserLogin(BaseModel):
    phone: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    user_id: int
    full_name: Optional[str] = None


class UserResponse(BaseModel):
    id: int
    phone: str
    full_name: Optional[str] = None
    role: str
    assigned_zone_id: Optional[int] = None
    
    # Region Info
    province_name: Optional[str] = None
    regency_name: Optional[str] = None
    district_name: Optional[str] = None
    village_name: Optional[str] = None
    full_address: Optional[str] = None
    
    is_active: bool
    created_at: str


class UserUpdate(BaseModel):
    role: Optional[str] = Field(None, pattern="^(user|petugas|admin)$")
    assigned_zone_id: Optional[int] = None
    province_id: Optional[str] = None
    regency_id: Optional[str] = None
    district_id: Optional[str] = None
    village_id: Optional[str] = None


# --- Field Report Schemas ---
class FieldReportCreate(BaseModel):
    # Location name is auto-generated from regions, so it's optional in input
    location_name: Optional[str] = None 
    province_id: str
    regency_id: str
    district_id: str
    village_id: str
    zone_id: Optional[int] = None
    kelurahan: Optional[str] = None
    kecamatan: Optional[str] = None
    kota: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    disaster_type: str = Field(..., pattern="^(flood|landslide|earthquake|fire|tsunami|other)$")
    severity: str = Field(default="moderate", pattern="^(minor|moderate|severe|extreme)$")
    water_level_cm: Optional[int] = None
    affected_people: Optional[int] = None
    road_accessible: bool = True
    needs_evacuation: bool = False
    description: Optional[str] = None
    photo_url: Optional[str] = None


class FieldReportUpdate(BaseModel):
    severity: Optional[str] = Field(None, pattern="^(minor|moderate|severe|extreme)$")
    water_level_cm: Optional[int] = None
    affected_people: Optional[int] = None
    road_accessible: Optional[bool] = None
    needs_evacuation: Optional[bool] = None
    description: Optional[str] = None
    status: Optional[str] = Field(None, pattern="^(active|resolved|outdated)$")


class FieldReportResponse(BaseModel):
    id: int
    petugas_id: int
    petugas_name: Optional[str] = None
    zone_id: Optional[int] = None
    location_name: str
    kelurahan: Optional[str] = None
    kecamatan: Optional[str] = None
    kota: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    disaster_type: str
    severity: str
    water_level_cm: Optional[int] = None
    affected_people: Optional[int] = None
    road_accessible: bool
    needs_evacuation: bool
    description: Optional[str] = None
    photo_url: Optional[str] = None
    status: str
    created_at: str
    updated_at: str


class AISummaryResponse(BaseModel):
    id: int
    location_name: str
    zone_id: Optional[int] = None
    kelurahan: Optional[str] = None
    kecamatan: Optional[str] = None
    kota: Optional[str] = None
    summary_text: str
    risk_level: int
    current_status: Optional[str] = None
    key_findings: Optional[List[str]] = []
    recommendations: Optional[List[str]] = []
    total_reports: int
    last_report_at: Optional[str] = None
    updated_at: str


    updated_at: str


# ============================================================
# AUTH UTILITIES (JWT + Password Hashing)
# ============================================================

JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "disaster-app-secret-key-change-in-production")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_HOURS = 24

# Gunakan pbkdf2_sha256 untuk menghindari masalah kompatibilitas bcrypt di Windows
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")
security_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_jwt_token(user_id: int, role: str) -> str:
    payload = {
        "sub": str(user_id),
        "role": role,
        "exp": datetime.utcnow() + timedelta(hours=JWT_EXPIRE_HOURS),
        "iat": datetime.utcnow(),
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def decode_jwt_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        return payload
    except JWTError:
        return None


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
) -> dict:
    """Dependency: ambil user dari JWT token"""
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token tidak ditemukan. Silakan login terlebih dahulu.",
        )

    payload = decode_jwt_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token tidak valid atau sudah kadaluarsa.",
        )

    user_id = int(payload["sub"])
    role = payload.get("role", "user")

    # Verify user exists
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM users WHERE id = ? AND is_active = 1", (user_id,))
        user = await cursor.fetchone()

    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User tidak ditemukan.")

    return {
        "id": user["id"],
        "phone": user["phone"],
        "full_name": user["full_name"],
        "role": user["role"],
        "assigned_zone_id": user["assigned_zone_id"],
    }


def require_role(*roles: str):
    """Dependency factory: validasi role user"""
    async def role_checker(current_user: dict = Depends(get_current_user)):
        if current_user["role"] not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Akses ditolak. Hanya {', '.join(roles)} yang diizinkan.",
            )
        return current_user
    return role_checker


# ============================================================
# AI PROCESSING SERVICE
# ============================================================

SEVERITY_MAP = {"minor": 1, "moderate": 2, "severe": 3, "extreme": 4}
STATUS_MAP = {1: "aman", 2: "waspada", 3: "siaga", 4: "darurat"}
DISASTER_LABELS = {
    "flood": "Banjir", "landslide": "Tanah Longsor", "earthquake": "Gempa Bumi",
    "fire": "Kebakaran", "tsunami": "Tsunami", "other": "Bencana Lainnya",
}


async def process_ai_summary(location_name: str):
    """
    Proses semua field_reports aktif untuk satu lokasi → buat ringkasan AI.
    Dipanggil setiap kali petugas submit/update/hapus laporan.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        # Ambil semua laporan aktif untuk lokasi ini
        cursor = await db.execute(
            "SELECT * FROM field_reports WHERE location_name = ? AND status = 'active' ORDER BY created_at DESC",
            (location_name,),
        )
        reports = await cursor.fetchall()

        if not reports:
            # Tidak ada laporan aktif → hapus ringkasan lama jika ada
            await db.execute("DELETE FROM ai_summaries WHERE location_name = ?", (location_name,))
            await db.commit()
            return

        # === ANALISIS DATA ===
        total = len(reports)
        latest = reports[0]

        # Ambil info lokasi dari laporan terbaru
        kelurahan = latest["kelurahan"]
        kecamatan = latest["kecamatan"]
        kota = latest["kota"]
        zone_id = latest["zone_id"]
        disaster_type = latest["disaster_type"]

        # Hitung rata-rata severity
        severity_scores = [SEVERITY_MAP.get(r["severity"], 2) for r in reports]
        avg_severity = sum(severity_scores) / len(severity_scores)

        # Hitung risk level (1-5)
        if avg_severity >= 3.5:
            risk_level = 5
        elif avg_severity >= 3.0:
            risk_level = 4
        elif avg_severity >= 2.0:
            risk_level = 3
        elif avg_severity >= 1.5:
            risk_level = 2
        else:
            risk_level = 1

        current_status = STATUS_MAP.get(min(risk_level, 4), "waspada")

        # Hitung statistik
        water_levels = [r["water_level_cm"] for r in reports if r["water_level_cm"]]
        avg_water = round(sum(water_levels) / len(water_levels)) if water_levels else None

        affected_counts = [r["affected_people"] for r in reports if r["affected_people"]]
        total_affected = sum(affected_counts) if affected_counts else 0

        road_blocked = any(not r["road_accessible"] for r in reports)
        evac_needed = any(r["needs_evacuation"] for r in reports)

        disaster_label = DISASTER_LABELS.get(disaster_type, disaster_type)
        last_report_time = latest["created_at"]

        # === GENERATE RINGKASAN (Bahasa Indonesia) ===
        summary_parts = [
            f"📊 **Ringkasan Kondisi {disaster_label} di {location_name}**",
            f"(Berdasarkan {total} laporan petugas lapangan)",
            "",
            f"**Status:** {current_status.upper()} (Level Risiko: {risk_level}/5)",
        ]

        if avg_water is not None:
            summary_parts.append(f"**Tinggi Air Rata-rata:** {avg_water} cm")
        if total_affected > 0:
            summary_parts.append(f"**Estimasi Warga Terdampak:** {total_affected} orang")
        if road_blocked:
            summary_parts.append("**Akses Jalan:** ⚠️ SEBAGIAN TERTUTUP")
        else:
            summary_parts.append("**Akses Jalan:** ✅ Masih dapat dilalui")
        if evac_needed:
            summary_parts.append("**Evakuasi:** 🚨 DIPERLUKAN")
        else:
            summary_parts.append("**Evakuasi:** Belum diperlukan")

        # Tambahkan deskripsi terbaru
        if latest["description"]:
            summary_parts.append(f"\n**Laporan Terbaru:** {latest['description']}")

        summary_text = "\n".join(summary_parts)

        # === KEY FINDINGS ===
        key_findings = []
        if avg_water and avg_water > 100:
            key_findings.append(f"Tinggi air melebihi 1 meter ({avg_water} cm)")
        if evac_needed:
            key_findings.append("Evakuasi diperlukan di lokasi ini")
        if road_blocked:
            key_findings.append("Akses jalan terputus/terbatas")
        if total_affected > 50:
            key_findings.append(f"Jumlah warga terdampak signifikan ({total_affected} orang)")
        if total > 3:
            key_findings.append(f"Sudah ada {total} laporan dari petugas")

        # === REKOMENDASI ===
        recommendations = []
        if risk_level >= 4:
            recommendations.append("Segera lakukan evakuasi warga ke tempat aman")
            recommendations.append("Koordinasi dengan BPBD dan SAR setempat")
        elif risk_level >= 3:
            recommendations.append("Tingkatkan kewaspadaan, siapkan jalur evakuasi")
            recommendations.append("Pantau ketinggian air secara berkala")
        else:
            recommendations.append("Tetap waspada dan pantau perkembangan")

        if road_blocked:
            recommendations.append("Cari rute alternatif untuk akses darurat")
        if avg_water and avg_water > 50:
            recommendations.append("Matikan aliran listrik di area terdampak")

        # === SIMPAN/UPDATE ke ai_summaries (UPSERT) ===
        now = datetime.utcnow().isoformat()
        await db.execute(
            """INSERT INTO ai_summaries
               (location_name, zone_id, kelurahan, kecamatan, kota,
                summary_text, risk_level, current_status, key_findings,
                recommendations, total_reports, last_report_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(location_name) DO UPDATE SET
                zone_id = excluded.zone_id,
                kelurahan = excluded.kelurahan,
                kecamatan = excluded.kecamatan,
                kota = excluded.kota,
                summary_text = excluded.summary_text,
                risk_level = excluded.risk_level,
                current_status = excluded.current_status,
                key_findings = excluded.key_findings,
                recommendations = excluded.recommendations,
                total_reports = excluded.total_reports,
                last_report_at = excluded.last_report_at,
                updated_at = excluded.updated_at
            """,
            (location_name, zone_id, kelurahan, kecamatan, kota,
             summary_text, risk_level, current_status,
             json.dumps(key_findings, ensure_ascii=False),
             json.dumps(recommendations, ensure_ascii=False),
             total, last_report_time, now),
        )
        await db.commit()
        print(f"[AI] Ringkasan untuk '{location_name}' diperbarui (risk={risk_level}, status={current_status})")


# ============================================================
# SEED DEFAULT PETUGAS
# ============================================================

async def seed_users():
    """Seed default admin & petugas accounts"""
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute("SELECT COUNT(*) FROM users")
        count = (await cursor.fetchone())[0]

        if count == 0:
            # Admin default
            await db.execute(
                """INSERT INTO users (phone, password_hash, full_name, role)
                   VALUES (?, ?, ?, ?)""",
                ("08111111111", hash_password("admin123"), "Administrator", "admin"),
            )

            # Petugas per zona
            petugas_data = [
                ("08200000001", "Petugas Kampung Melayu", 1),
                ("08200000002", "Petugas Bidara Cina", 2),
                ("08200000003", "Petugas Cipinang Melayu", 3),
                ("08200000004", "Petugas Cawang", 4),
                ("08200000005", "Petugas Kemang", 5),
            ]
            for phone, name, zone_id in petugas_data:
                await db.execute(
                    """INSERT INTO users (phone, password_hash, full_name, role, assigned_zone_id)
                       VALUES (?, ?, ?, ?, ?)""",
                    (phone, hash_password("petugas123"), name, "petugas", zone_id),
                )
            print(f"[OK] Seeded 1 admin + {len(petugas_data)} petugas")
            await db.commit()


# ============================================================
# EXTERNAL REGIONAL API (Proxy & Validation)
# ============================================================
REGIONAL_API_BASE_URL = "https://api-regional-indonesia.vercel.app/api"

async def validate_region_hierarchy(prov_id: str, city_id: str, dist_id: str, vill_id: str):
    """
    Validasi hierarki wilayah ke API Eksternal dan Return Nama Wilayah
    Provinsi -> Kota/Kab -> Kecamatan -> Kelurahan
    Returns: (prov_name, city_name, dist_name, vill_name)
    """
    async with httpx.AsyncClient() as client:
        # 0. Get Province Name (Optional optimization: fetch list and find, or just trust ID if valid?)
        # To be safe and get name, let's fetch provinces.
        resp = await client.get(f"{REGIONAL_API_BASE_URL}/provinces")
        if resp.status_code != 200:
             raise HTTPException(502, "Failed to fetch provinces")
        
        # Helper to find name safely
        def find_name(data_list, target_id):
             for item in data_list:
                  if item["id"] == target_id:
                       return item["name"]
             return None

        provinces = resp.json()
        prov_list = provinces.get("data", []) if isinstance(provinces, dict) else provinces
        prov_name = find_name(prov_list, prov_id)
        if not prov_name:
             raise HTTPException(400, f"Invalid Province ID: {prov_id}")

        # 1. Cek Kota ada di Provinsi
        # Note: API endpoint is 'cities', but we use 'regencies' as internal variable name for consistency
        resp = await client.get(f"{REGIONAL_API_BASE_URL}/cities/{prov_id}")
        if resp.status_code != 200:
            raise HTTPException(400, "Invalid Province ID for Cities")
        data = resp.json()
        regencies = data.get("data", []) if isinstance(data, dict) else data
        
        city_name = find_name(regencies, city_id)
        if not city_name:
            raise HTTPException(400, f"Kota ID {city_id} tidak ada di Provinsi {prov_id}")

        # 2. Cek Kecamatan ada di Kota
        resp = await client.get(f"{REGIONAL_API_BASE_URL}/districts/{city_id}")
        if resp.status_code != 200:
            raise HTTPException(400, "Invalid Regency ID for Districts")
        data = resp.json()
        districts = data.get("data", []) if isinstance(data, dict) else data
        
        dist_name = find_name(districts, dist_id)
        if not dist_name:
            raise HTTPException(400, f"Kecamatan ID {dist_id} tidak ada di Kota {city_id}")

        # 3. Cek Kelurahan ada di Kecamatan
        resp = await client.get(f"{REGIONAL_API_BASE_URL}/villages/{dist_id}")
        if resp.status_code != 200:
            raise HTTPException(400, "Invalid District ID for Villages")
        data = resp.json()
        villages = data.get("data", []) if isinstance(data, dict) else data
        
        vill_name = find_name(villages, vill_id)
        if not vill_name:
            raise HTTPException(400, f"Kelurahan ID {vill_id} tidak ada di Kecamatan {dist_id}")
            
    return prov_name, city_name, dist_name, vill_name


# ============================================================
# LIFESPAN
# ============================================================
# ============================================================

def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate distance between two GPS points in kilometers"""
    R = 6371
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return R * c


# Emergency chat intents
EMERGENCY_INTENTS = {
    "banjir": {
        "keywords": ["banjir", "air", "genangan", "terendam", "kebanjiran"],
        "response": """🌊 **Panduan Keselamatan Banjir:**

1. **Jangan panik**, tetap tenang
2. **Matikan listrik** jika air mulai masuk rumah
3. **Pindahkan** barang berharga ke tempat tinggi
4. **Siapkan** tas darurat (dokumen, obat, makanan)
5. **Evakuasi** ke tempat lebih tinggi jika air terus naik

📞 **Kontak Darurat:**
- BNPB: 117
- SAR: 115
- PMI: 021-7992325

💡 Gunakan endpoint `/api/v1/evacuation/shelters/nearby` untuk mencari posko evakuasi terdekat!""",
        "suggestions": ["Cari posko evakuasi", "Lihat status banjir Jakarta", "Info cuaca terkini"],
    },
    "gempa": {
        "keywords": ["gempa", "goyang", "berguncang", "earthquake"],
        "response": """🏚️ **Panduan Keselamatan Gempa:**

**Saat Gempa: DROP - COVER - HOLD ON**
1. **DROP** - Jatuhkan diri ke lantai
2. **COVER** - Lindungi kepala, berlindung di bawah meja
3. **HOLD ON** - Pegang kuat sampai guncangan berhenti

**Setelah Gempa:**
- Keluar dari bangunan dengan hati-hati
- Jauhi bangunan, tiang listrik, pohon
- Waspada gempa susulan

📞 BMKG: 021-4246321 | BNPB: 117

💡 Gunakan endpoint `/api/v1/earthquakes/latest` untuk data gempa terkini dari BMKG!""",
        "suggestions": ["Lihat gempa terkini", "Cari lokasi aman", "Info tsunami"],
    },
    "kebakaran": {
        "keywords": ["kebakaran", "api", "terbakar", "asap", "fire"],
        "response": """🔥 **Panduan Keselamatan Kebakaran:**

1. **Segera keluar** dari bangunan
2. **Jangan gunakan lift**, gunakan tangga
3. **Merangkak** jika asap tebal
4. **Tutup hidung** dengan kain basah
5. **Hubungi 113** (Damkar)

⚠️ Jika terjebak:
- Tutup celah pintu dengan kain basah
- Beri tanda dari jendela
- Jangan buka pintu yang terasa panas

📞 Damkar: **113**""",
        "suggestions": ["Hubungi Damkar 113", "Cari posko evakuasi"],
    },
    "longsor": {
        "keywords": ["longsor", "tanah longsor", "landslide", "tanah amblas"],
        "response": """⛰️ **Panduan Keselamatan Longsor:**

**Tanda-tanda Longsor:**
- Retakan di tanah atau dinding
- Air keruh dari lereng
- Pohon miring tiba-tiba

**Yang Harus Dilakukan:**
1. **Segera tinggalkan** area berbahaya
2. **Menjauhi** aliran sungai atau lembah
3. **Hindari** daerah lereng
4. **Hubungi** pihak berwenang

📞 BNPB: **117**""",
        "suggestions": ["Laporkan kondisi", "Area aman terdekat"],
    },
    "evakuasi": {
        "keywords": ["evakuasi", "mengungsi", "pengungsian", "shelter", "tempat aman", "posko"],
        "response": """🏃 **Informasi Evakuasi:**

Saya bisa membantu Anda menemukan:
1. **Posko evakuasi** terdekat  → `/api/v1/evacuation/shelters/nearby`
2. **Zona rawan bencana** → `/api/v1/zones/nearby`
3. **Peringatan aktif** → `/api/v1/alerts/active`

Kirimkan koordinat lokasi Anda (lat, lng) untuk mendapat informasi akurat.""",
        "suggestions": ["Cari posko terdekat", "Lihat peta zona bencana"],
    },
}


def classify_intent(message: str) -> tuple[str, float]:
    """
    Klasifikasi intent sederhana berdasarkan keyword matching.
    Returns: (intent, confidence)
    """
    message = message.lower()
    
    # Cek intent lokasi secara eksplisit (priority high)
    location_keywords = [
        "kondisi", "situasi", "status", "info", "laporan", 
        "daerah", "wilayah", "provinsi", "kota", "kabupaten", 
        "kecamatan", "desa", "kelurahan", "di mana", "dimana"
    ]
    
    # Jika ada keyword lokasi DAN pesan cukup panjang (indikasi ada nama tempat)
    if any(k in message for k in location_keywords) and len(message) > 10:
         # Cek apakah bukan pertanyaan panduan umum (misal "info gempa" -> general/gempa)
         if not any(x in message for x in ["panduan", "cara", "apa yang harus", "pengertian"]):
             return "location_report", 0.85

    for intent, data in EMERGENCY_INTENTS.items():
        for keyword in data["keywords"]:
            if keyword in message:
                return intent, 0.9
    
    return "general", 0.5


# ============================================================
# FASTAPI APPLICATION
# ============================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle - init DB on startup"""
    print("[*] Starting Disaster Preparedness API...")
    await init_database()
    await seed_database()
    await seed_users()
    print("[OK] Server ready! Open http://localhost:8000/docs")
    yield
    print("[*] Shutting down...")


app = FastAPI(
    title="🚨 Disaster Preparedness API",
    description="""
## API Kesiapsiagaan Bencana Indonesia

Backend dengan **data real-time** dari:
- **BMKG** - Data gempa bumi dan prakiraan cuaca
- **PetaBencana.id** - Data banjir real-time
- **Database SQLite** - Zona rawan bencana & posko evakuasi Jakarta
- **👷 Petugas Lapangan** - Data input petugas per daerah + AI Pre-Processing

### Sumber Data
| Data | Sumber | Status |
|------|--------|--------|
| Gempa Bumi | BMKG API | ✅ Real-time |
| Prakiraan Cuaca | BMKG API | ✅ Real-time |
| Status Banjir | PetaBencana.id | ✅ Real-time |
| Zona Rawan | Database (BNPB/BPBD) | ✅ Data Faktual |
| Posko Evakuasi | Database (BPBD) | ✅ Data Faktual |
| Data Petugas | Input Petugas + AI | ✅ Pre-Processed |

### Akun Default
| Role | Phone | Password |
|------|-------|----------|
| Admin | 08111111111 | admin123 |
| Petugas | 08200000001-05 | petugas123 |
""",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# EXTERNAL REGIONAL API PROXY ENDPOINTS
# ============================================================

@app.get("/api/v1/proxy/provinces", tags=["🗺️ Data Wilayah"])
async def get_provinces():
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(f"{REGIONAL_API_BASE_URL}/provinces")
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            print(f"[ERROR] Proxy Provinces: {e}")
            raise HTTPException(502, f"External API Error: {str(e)}")

@app.get("/api/v1/proxy/cities/{prov_id}", tags=["🗺️ Data Wilayah"])
async def get_cities(prov_id: str):
    async with httpx.AsyncClient() as client:
        try:
            url = f"{REGIONAL_API_BASE_URL}/cities/{prov_id}"
            print(f"[INFO] Proxy Cities URL: {url}")
            resp = await client.get(url)
            # Check if content is JSON
            try:
                data = resp.json()
                # Ensure we return a consistent format if possible, 
                # but for simplicity we'll just forward what we get.
                return data
            except:
                print(f"[ERROR] Invalid JSON from External API: {resp.text[:200]}")
                raise HTTPException(502, f"External API returned invalid JSON. Status: {resp.status_code}")
        except Exception as e:
            print(f"[ERROR] Proxy Cities: {e}")
            raise HTTPException(502, f"External API Error: {str(e)}")

@app.get("/api/v1/proxy/districts/{city_id}", tags=["🗺️ Data Wilayah"])
async def get_districts(city_id: str):
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(f"{REGIONAL_API_BASE_URL}/districts/{city_id}")
            return resp.json()
        except Exception as e:
             raise HTTPException(502, f"External API Error: {str(e)}")

@app.get("/api/v1/proxy/villages/{dist_id}", tags=["🗺️ Data Wilayah"])
async def get_villages(dist_id: str):
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(f"{REGIONAL_API_BASE_URL}/villages/{dist_id}")
            return resp.json()
        except Exception as e:
             raise HTTPException(502, f"External API Error: {str(e)}")


# ============================================================
# SYSTEM ENDPOINTS
# ============================================================

@app.get("/", tags=["🏠 System"])
async def root():
    """Root - Info API dan link dokumentasi"""
    return {
        "message": "🚨 Welcome to Disaster Preparedness API",
        "version": "2.0.0",
        "data_mode": "REAL-TIME (BMKG + PetaBencana.id)",
        "docs": "/docs",
        "endpoints": {
            "health": "/health",
            "alerts": "/api/v1/alerts/active",
            "zones": "/api/v1/zones/nearby?lat=-6.21&lng=106.85",
            "shelters": "/api/v1/evacuation/shelters/nearby?lat=-6.21&lng=106.85",
            "earthquakes": "/api/v1/earthquakes/latest",
            "weather": "/api/v1/weather/forecast",
            "chatbot": "/api/v1/chatbot/message",
        },
    }


@app.get("/health", response_model=HealthResponse, tags=["🏠 System"])
async def health_check():
    """Health check - Status server dan koneksi database"""
    db_status = "unknown"
    try:
        async with aiosqlite.connect(DB_PATH) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM zones")
            count = (await cursor.fetchone())[0]
            db_status = f"connected ({count} zones)"
    except Exception as e:
        db_status = f"error: {e}"

    return HealthResponse(
        status="healthy",
        version="2.0.0",
        timestamp=datetime.utcnow().isoformat(),
        database=db_status,
        data_sources=["BMKG", "PetaBencana.id", "SQLite"],
    )


# ============================================================
# EARTHQUAKE ENDPOINTS (Data Real-Time dari BMKG)
# ============================================================

@app.get("/api/v1/earthquakes/latest", tags=["🌋 Gempa Bumi (BMKG)"])
async def get_latest_earthquake():
    """
    Gempa terbaru dari BMKG (real-time).

    Data diambil langsung dari API publik BMKG:
    `https://data.bmkg.go.id/DataMKG/TEWS/autogempa.json`
    """
    if not SERVICES_AVAILABLE:
        raise HTTPException(503, "BMKG service not available")

    data = await fetch_latest_earthquake()
    if not data:
        raise HTTPException(503, "Gagal mengambil data gempa dari BMKG")
    return {"status": "success", "source": "BMKG (real-time)", "data": data}


@app.get("/api/v1/earthquakes/recent", tags=["🌋 Gempa Bumi (BMKG)"])
async def get_recent_earthquakes():
    """
    15 gempa terkini M5+ dari BMKG (real-time).

    Data diambil dari:
    `https://data.bmkg.go.id/DataMKG/TEWS/gempaterkini.json`
    """
    if not SERVICES_AVAILABLE:
        raise HTTPException(503, "BMKG service not available")

    data = await fetch_recent_earthquakes()
    return {
        "status": "success",
        "source": "BMKG (real-time)",
        "total": len(data),
        "data": data,
    }


@app.get("/api/v1/earthquakes/felt", tags=["🌋 Gempa Bumi (BMKG)"])
async def get_felt_earthquakes():
    """
    15 gempa yang dirasakan dari BMKG (real-time).

    Data diambil dari:
    `https://data.bmkg.go.id/DataMKG/TEWS/gempadirasakan.json`
    """
    if not SERVICES_AVAILABLE:
        raise HTTPException(503, "BMKG service not available")

    data = await fetch_felt_earthquakes()
    return {
        "status": "success",
        "source": "BMKG (real-time)",
        "total": len(data),
        "data": data,
    }


# ============================================================
# WEATHER ENDPOINTS (Data Real-Time dari BMKG)
# ============================================================

@app.get("/api/v1/weather/forecast", tags=["🌤️ Cuaca (BMKG)"])
async def get_weather_forecast(
    adm4: str = Query(
        "31.71.01.1001",
        description="Kode wilayah administrasi tingkat IV (kelurahan). "
                    "Default: Gambir, Jakarta Pusat. "
                    "Contoh lain: 31.74.01.1001 (Matraman, Jaktim), "
                    "31.75.01.1001 (Pesanggrahan, Jaksel)"
    )
):
    """
    Prakiraan cuaca 3 hari dari BMKG (real-time).

    Data diambil dari:
    `https://api.bmkg.go.id/publik/prakiraan-cuaca?adm4={kode_wilayah}`

    **Kode Wilayah Jakarta:**
    - `31.71.01.1001` → Gambir, Jakarta Pusat
    - `31.72.01.1001` → Koja, Jakarta Utara
    - `31.74.01.1001` → Matraman, Jakarta Timur
    - `31.75.01.1001` → Pesanggrahan, Jakarta Selatan
    """
    if not SERVICES_AVAILABLE:
        raise HTTPException(503, "BMKG service not available")

    data = await fetch_weather_forecast(adm4)
    if not data:
        raise HTTPException(503, "Gagal mengambil prakiraan cuaca dari BMKG")
    return {"status": "success", "source": "BMKG (real-time)", "data": data}


# ============================================================
# FLOOD ENDPOINTS (Data Real-Time dari PetaBencana.id)
# ============================================================

@app.get("/api/v1/floods/status", tags=["🌊 Banjir (PetaBencana.id)"])
async def get_flood_status(
    region: str = Query(
        "ID-JK",
        description="Kode wilayah: ID-JK (Jakarta), ID-JB (Jabar), "
                    "ID-JI (Jatim), ID-JT (Jateng)"
    ),
    minimum_state: int = Query(1, ge=1, le=4, description="Minimum state banjir (1-4)")
):
    """
    Status banjir real-time dari PetaBencana.id.

    Data crowdsourced dari laporan warga:
    `https://data.petabencana.id/floods?admin={region}`

    **Level Banjir:**
    - State 1: Waspada (10-70 cm)
    - State 2: Siaga (70-150 cm)
    - State 3: Siaga (150-250 cm)
    - State 4: Awas (> 250 cm)
    """
    if not SERVICES_AVAILABLE:
        raise HTTPException(503, "PetaBencana service not available")

    data = await fetch_flood_data(region, minimum_state)
    if not data:
        raise HTTPException(503, "Gagal mengambil data banjir dari PetaBencana.id")
    return {"status": "success", "source": "PetaBencana.id (real-time)", "data": data}


@app.get("/api/v1/floods/reports", tags=["🌊 Banjir (PetaBencana.id)"])
async def get_flood_reports(
    hours: int = Query(6, ge=1, le=72, description="Periode (jam terakhir)")
):
    """
    Laporan bencana terbaru dari warga (crowdsourced) via PetaBencana.id.

    Data dari: `https://data.petabencana.id/reports`
    """
    if not SERVICES_AVAILABLE:
        raise HTTPException(503, "PetaBencana service not available")

    timeperiod = hours * 3600
    data = await fetch_recent_reports(timeperiod)
    return {
        "status": "success",
        "source": "PetaBencana.id (real-time)",
        "period": f"{hours} jam terakhir",
        "total": len(data),
        "data": data,
    }


# ============================================================
# ALERTS ENDPOINT (Gabungan BMKG + PetaBencana)
# ============================================================

@app.get("/api/v1/alerts/active", response_model=None, tags=["🚨 Peringatan Bencana"])
async def get_active_alerts():
    """
    Peringatan bencana aktif (gabungan data real-time).

    Data digabung dari:
    - **BMKG** → Peringatan gempa & potensi tsunami
    - **PetaBencana.id** → Peringatan banjir real-time

    Setiap alert memiliki severity: minor → moderate → severe → extreme
    """
    alerts = []

    if SERVICES_AVAILABLE:
        # 1) Fetch flood alerts from PetaBencana.id
        try:
            flood_data = await fetch_flood_data("ID-JK", minimum_state=1)
            flood_alerts = convert_flood_to_alerts(flood_data)
            alerts.extend(flood_alerts)
        except Exception as e:
            print(f"⚠️ Gagal fetch flood data: {e}")

        # 2) Fetch earthquake alert from BMKG
        try:
            eq_data = await fetch_latest_earthquake()
            if eq_data:
                # Only create alert if earthquake is significant
                try:
                    magnitude = float(eq_data.get("magnitude", "0"))
                except (ValueError, TypeError):
                    magnitude = 0

                if magnitude >= 4.0:
                    severity = "minor"
                    if magnitude >= 5.0:
                        severity = "moderate"
                    if magnitude >= 6.0:
                        severity = "severe"
                    if magnitude >= 7.0:
                        severity = "extreme"

                    potensi = eq_data.get("potensi", "")
                    if "tsunami" in potensi.lower():
                        severity = "extreme"

                    alerts.append({
                        "id": 2000,
                        "identifier": f"eq-bmkg-{eq_data.get('datetime', '')}",
                        "severity": severity,
                        "urgency": "immediate" if magnitude >= 5.5 else "expected",
                        "headline": f"🌋 GEMPA M{eq_data['magnitude']} - {eq_data.get('wilayah', '')}",
                        "description": (
                            f"Gempa bumi M{eq_data['magnitude']} pada {eq_data.get('tanggal', '')} "
                            f"{eq_data.get('jam', '')}. Kedalaman: {eq_data.get('kedalaman', '')}. "
                            f"Wilayah: {eq_data.get('wilayah', '')}. "
                            f"Potensi: {potensi}"
                        ),
                        "event_type": "earthquake",
                        "source": "BMKG",
                        "sent_at": eq_data.get("datetime", datetime.utcnow().isoformat()),
                    })
        except Exception as e:
            print(f"⚠️ Gagal fetch earthquake data: {e}")

    if not alerts:
        # Fallback message jika tidak ada peringatan aktif
        alerts.append({
            "id": 0,
            "identifier": "info-no-active-alerts",
            "severity": "minor",
            "urgency": "past",
            "headline": "ℹ️ Tidak ada peringatan bencana aktif saat ini",
            "description": "Saat ini tidak ada peringatan bencana aktif di wilayah yang dipantau. Tetap waspada.",
            "event_type": "info",
            "source": "System",
            "sent_at": datetime.utcnow().isoformat(),
        })

    return {
        "status": "success",
        "sources": ["BMKG", "PetaBencana.id"],
        "total": len(alerts),
        "data": alerts,
    }


# ============================================================
# ZONES ENDPOINT (Data Faktual dari SQLite)
# ============================================================

@app.get("/api/v1/zones/nearby", response_model=List[ZoneResponse], tags=["🗺️ Zona Rawan Bencana"])
async def get_nearby_zones(
    lat: float = Query(..., ge=-90, le=90, description="Latitude lokasi Anda"),
    lng: float = Query(..., ge=-180, le=180, description="Longitude lokasi Anda"),
    radius: float = Query(10.0, ge=0.1, le=100, description="Radius pencarian (km)"),
    disaster_type: Optional[str] = Query(
        None,
        description="Filter tipe bencana: flood, landslide, earthquake"
    ),
):
    """
    Cari zona rawan bencana terdekat dari lokasi Anda.

    Data dari **BNPB/BPBD DKI Jakarta** - lokasi faktual kawasan rawan banjir
    dan longsor di Jakarta.

    **Contoh:**
    - Jakarta Timur: `lat=-6.22, lng=106.86`
    - Jakarta Selatan: `lat=-6.26, lng=106.81`
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        if disaster_type:
            cursor = await db.execute(
                "SELECT * FROM zones WHERE is_active = 1 AND disaster_type = ?",
                (disaster_type,)
            )
        else:
            cursor = await db.execute("SELECT * FROM zones WHERE is_active = 1")

        rows = await cursor.fetchall()

    zones = []
    for row in rows:
        distance = haversine_distance(lat, lng, row["lat"], row["lng"])
        if distance <= radius:
            zones.append(ZoneResponse(
                id=row["id"],
                name=row["name"],
                description=row["description"],
                disaster_type=row["disaster_type"],
                risk_level=row["risk_level"],
                lat=row["lat"],
                lng=row["lng"],
                kelurahan=row["kelurahan"],
                kecamatan=row["kecamatan"],
                kota=row["kota"],
                distance_km=round(distance, 2),
            ))

    zones.sort(key=lambda x: x.distance_km)
    return zones


@app.get("/api/v1/zones", response_model=List[ZoneResponse], tags=["🗺️ Zona Rawan Bencana"])
async def get_all_zones(
    disaster_type: Optional[str] = Query(None, description="Filter: flood, landslide, earthquake"),
):
    """
    Daftar semua zona rawan bencana yang terdaftar di database.
    Data faktual dari BNPB/BPBD DKI Jakarta.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        if disaster_type:
            cursor = await db.execute(
                "SELECT * FROM zones WHERE is_active = 1 AND disaster_type = ? ORDER BY risk_level DESC",
                (disaster_type,)
            )
        else:
            cursor = await db.execute("SELECT * FROM zones WHERE is_active = 1 ORDER BY risk_level DESC")

        rows = await cursor.fetchall()

    return [
        ZoneResponse(
            id=row["id"],
            name=row["name"],
            description=row["description"],
            disaster_type=row["disaster_type"],
            risk_level=row["risk_level"],
            lat=row["lat"],
            lng=row["lng"],
            kelurahan=row["kelurahan"],
            kecamatan=row["kecamatan"],
            kota=row["kota"],
        )
        for row in rows
    ]


# ============================================================
# SHELTERS / EVACUATION ENDPOINTS (Data Faktual dari SQLite)
# ============================================================

@app.get("/api/v1/evacuation/shelters/nearby", response_model=List[ShelterResponse],
         tags=["🏃 Evakuasi & Shelter"])
async def get_nearby_shelters(
    lat: float = Query(..., ge=-90, le=90, description="Latitude lokasi Anda"),
    lng: float = Query(..., ge=-180, le=180, description="Longitude lokasi Anda"),
    radius: float = Query(10.0, ge=0.1, le=50, description="Radius pencarian (km)"),
    type: Optional[str] = Query(None, description="Filter: school, mosque, stadium, government_office, community_center"),
    open_only: bool = Query(True, description="Tampilkan hanya shelter yang buka"),
):
    """
    Cari posko evakuasi / shelter terdekat.

    Data dari **BPBD DKI Jakarta** - lokasi faktual posko yang biasa digunakan
    saat bencana banjir Jakarta.

    **Tipe Shelter:**
    - `school` = Sekolah
    - `mosque` = Masjid
    - `stadium` = GOR/Stadion
    - `government_office` = Kantor kelurahan/kecamatan
    - `community_center` = RPTRA/Balai warga
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        query = "SELECT * FROM shelters WHERE 1=1"
        params = []

        if open_only:
            query += " AND is_open = 1"
        if type:
            query += " AND type = ?"
            params.append(type)

        cursor = await db.execute(query, params)
        rows = await cursor.fetchall()

    shelters = []
    for row in rows:
        distance = haversine_distance(lat, lng, row["lat"], row["lng"])
        if distance <= radius:
            facilities = row["facilities"]
            if isinstance(facilities, str):
                try:
                    facilities = json.loads(facilities)
                except (json.JSONDecodeError, TypeError):
                    facilities = []

            shelters.append(ShelterResponse(
                id=row["id"],
                name=row["name"],
                address=row["address"],
                lat=row["lat"],
                lng=row["lng"],
                capacity=row["capacity"],
                current_occupancy=row["current_occupancy"],
                type=row["type"],
                facilities=facilities,
                contact=row["contact"],
                distance_km=round(distance, 2),
                is_open=bool(row["is_open"]),
            ))

    shelters.sort(key=lambda x: x.distance_km)
    return shelters


@app.get("/api/v1/evacuation/shelters", response_model=List[ShelterResponse],
         tags=["🏃 Evakuasi & Shelter"])
async def get_all_shelters():
    """
    Daftar semua posko evakuasi yang terdaftar di database.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM shelters ORDER BY capacity DESC")
        rows = await cursor.fetchall()

    return [
        ShelterResponse(
            id=row["id"],
            name=row["name"],
            address=row["address"],
            lat=row["lat"],
            lng=row["lng"],
            capacity=row["capacity"],
            current_occupancy=row["current_occupancy"],
            type=row["type"],
            facilities=json.loads(row["facilities"]) if isinstance(row["facilities"], str) else [],
            contact=row["contact"],
            is_open=bool(row["is_open"]),
        )
        for row in rows
    ]


# ============================================================
# CHATBOT ENDPOINT (Enhanced - dengan data petugas)
# ============================================================

async def find_location_summary(message: str) -> Optional[dict]:
    """Cari ringkasan AI berdasarkan nama lokasi yang disebutkan user"""
    message_lower = message.lower()

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        # Ambil semua ringkasan yang ada
        cursor = await db.execute("SELECT * FROM ai_summaries ORDER BY updated_at DESC")
        summaries = await cursor.fetchall()

        for s in summaries:
            # 1. Start with explicit columns
            search_candidates = [
                s["kelurahan"], s["kecamatan"], s["kota"]
            ]
            
            # 2. Add components from location_name (e.g. "Village, District, City, Province")
            if s["location_name"]:
                parts = [p.strip() for p in s["location_name"].split(",")]
                search_candidates.extend(parts)

            # 3. Check if any candidate is in the message
            for candidate in search_candidates:
                if candidate and len(candidate) > 3 and candidate.lower() in message_lower:
                    return dict(s)

        # Cek juga zona bencana dari DB zones
        cursor = await db.execute("SELECT kelurahan, kecamatan FROM zones WHERE is_active = 1")
        zones = await cursor.fetchall()
        for zone in zones:
            for field in ["kelurahan", "kecamatan"]:
                val = zone[field]
                if val and val.lower() in message_lower:
                    # Cari summary berdasarkan kelurahan/kecamatan
                    cursor2 = await db.execute(
                        "SELECT * FROM ai_summaries WHERE LOWER(kelurahan) = ? OR LOWER(kecamatan) = ? OR LOWER(location_name) LIKE ?",
                        (val.lower(), val.lower(), f"%{val.lower()}%"),
                    )
                    result = await cursor2.fetchone()
                    if result:
                        return dict(result)

    return None


@app.post("/api/v1/chatbot/message", response_model=ChatResponse, tags=["🤖 Chatbot Darurat"])
async def chat_message(chat: ChatMessage):
    """
    Chatbot darurat - Tanya panduan keselamatan bencana.

    Chatbot sekarang bisa menjawab berdasarkan **data petugas lapangan**!

    **Contoh pesan:**
    - "Bagaimana kondisi banjir di Kampung Melayu?"
    - "Banjir di rumah saya, harus bagaimana?"
    - "Kondisi di Bidara Cina sekarang?"
    - "Ada gempa, apa yang harus dilakukan?"
    - "Cari posko evakuasi"
    """
    # 1) Cek apakah user menyebut lokasi yang sudah ada data petugas
    location_data = await find_location_summary(chat.message)

    if location_data:
        # User menanyakan lokasi spesifik yang sudah ada datanya
        summary_text = location_data["summary_text"]
        risk_level = location_data["risk_level"]
        current_status = location_data.get("current_status", "waspada")
        last_report = location_data.get("last_report_at", "")

        # Tambahkan info waktu
        time_info = ""
        if last_report:
            time_info = f"\n\n🕐 *Data terakhir diperbarui: {last_report}*"

        # Tambahkan rekomendasi
        recs = []
        try:
            recs = json.loads(location_data.get("recommendations", "[]"))
        except (json.JSONDecodeError, TypeError):
            pass

        rec_text = ""
        if recs:
            rec_text = "\n\n💡 **Rekomendasi:**\n" + "\n".join(f"- {r}" for r in recs)

        response_text = f"{summary_text}{time_info}{rec_text}"

        suggestions = ["Cari posko evakuasi", "Panduan banjir", "Lihat semua ringkasan"]
        if risk_level >= 3:
            suggestions.insert(0, "Cari rute evakuasi")

        return ChatResponse(
            response=response_text,
            intent="location_report",
            confidence=0.95,
            suggestions=suggestions,
            timestamp=datetime.utcnow(),
        )

    # 2) Fallback ke intent classification standar
    intent, confidence = classify_intent(chat.message)

    if intent in EMERGENCY_INTENTS:
        data = EMERGENCY_INTENTS[intent]

        # Enrich with real earthquake data if asking about gempa
        response_text = data["response"]
        if intent == "gempa" and SERVICES_AVAILABLE:
            try:
                eq = await fetch_latest_earthquake()
                if eq:
                    response_text += (
                        f"\n\n📊 **Data Gempa Terkini (BMKG):**\n"
                        f"- Magnitude: M{eq.get('magnitude', '?')}\n"
                        f"- Lokasi: {eq.get('wilayah', '?')}\n"
                        f"- Kedalaman: {eq.get('kedalaman', '?')}\n"
                        f"- Waktu: {eq.get('tanggal', '?')} {eq.get('jam', '?')}\n"
                        f"- Potensi: {eq.get('potensi', 'Tidak berpotensi tsunami')}"
                    )
            except Exception:
                pass

        # Enrich banjir intent with petugas data summary
        if intent == "banjir":
            try:
                async with aiosqlite.connect(DB_PATH) as db:
                    db.row_factory = aiosqlite.Row
                    cursor = await db.execute(
                        "SELECT location_name, current_status, risk_level FROM ai_summaries ORDER BY risk_level DESC LIMIT 3"
                    )
                    top_summaries = await cursor.fetchall()
                    if top_summaries:
                        response_text += "\n\n📋 **Data Terkini dari Petugas Lapangan:**"
                        for s in top_summaries:
                            status_emoji = {"darurat": "🔴", "siaga": "🟠", "waspada": "🟡", "aman": "🟢"}
                            emoji = status_emoji.get(s["current_status"], "⚪")
                            response_text += f"\n- {emoji} {s['location_name']}: {s['current_status'].upper()} (Risk {s['risk_level']}/5)"
                        response_text += "\n\n💬 Tanyakan nama lokasi spesifik untuk detail lebih lanjut!"
            except Exception:
                pass

        return ChatResponse(
            response=response_text,
            intent=intent,
            confidence=confidence,
            suggestions=data["suggestions"],
            timestamp=datetime.utcnow(),
        )

    return ChatResponse(
        response="""Halo! Saya asisten kesiapsiagaan bencana dengan **data real-time**. 🚨

Saya bisa membantu dengan:
- 🌊 Panduan saat **banjir** + status banjir terkini
- 🏚️ Panduan saat **gempa** + data gempa dari BMKG
- 🔥 Panduan saat **kebakaran**
- ⛰️ Panduan saat **longsor**
- 🏃 Informasi **evakuasi** & posko terdekat
- 📊 Tanyakan **kondisi lokasi** (misal: "kondisi Kampung Melayu")

Ketik topik atau nama lokasi yang Anda butuhkan!""",
        intent="general",
        confidence=0.5,
        suggestions=["Panduan banjir", "Info gempa terkini", "Kondisi Kampung Melayu", "Cari posko evakuasi"],
        timestamp=datetime.utcnow(),
    )


# ============================================================
# AUTH ENDPOINTS (Register & Login)
# ============================================================

@app.post("/api/v1/auth/register", response_model=UserResponse, tags=["🔐 Autentikasi"])
async def register_user(data: UserRegister):
    """
    Register akun baru (Citizen/Warga).
    Role default dipaksa menjadi 'user'.
    Wajib menginput hierarki wilayah (Provinsi -> Kota -> Kec -> Kel).
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        # 1. Cek duplikat phone
        cursor = await db.execute("SELECT id FROM users WHERE phone = ?", (data.phone,))
        if await cursor.fetchone():
            raise HTTPException(400, "Nomor telepon sudah terdaftar")

        # 2. Force Role (Hanya bisa daftar sebagai user)
        role = "user"

        # 3. Validasi & Enrich Wilayah
        prov_name, city_name, dist_name, vill_name = await validate_region_hierarchy(
            data.province_id, data.regency_id, data.district_id, data.village_id
        )
        
        full_address = f"{vill_name}, {dist_name}, {city_name}, {prov_name}"

        # 4. Simpan ke DB
        await db.execute(
            """INSERT INTO users (
                phone, password_hash, full_name, role,
                province_id, regency_id, district_id, village_id,
                province_name, regency_name, district_name, village_name,
                full_address
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                data.phone, hash_password(data.password), data.full_name, role,
                data.province_id, data.regency_id, data.district_id, data.village_id,
                prov_name, city_name, dist_name, vill_name,
                full_address
            ),
        )
        await db.commit()

        cursor = await db.execute("SELECT * FROM users WHERE phone = ?", (data.phone,))
        user = await cursor.fetchone()

    return UserResponse(
        id=user["id"],
        phone=user["phone"],
        full_name=user["full_name"],
        role=user["role"],
        assigned_zone_id=user["assigned_zone_id"],
        province_name=user["province_name"],
        regency_name=user["regency_name"],
        district_name=user["district_name"],
        village_name=user["village_name"],
        full_address=user["full_address"],
        is_active=bool(user["is_active"]),
        created_at=user["created_at"],
    )


@app.post("/api/v1/auth/login", response_model=TokenResponse, tags=["🔐 Autentikasi"])
async def login_user(data: UserLogin):
    """
    Login dan dapatkan JWT token.

    Gunakan token di header: `Authorization: Bearer <token>`

    **Akun default:**
    - Admin: phone=`08111111111`, password=`admin123`
    - Petugas: phone=`08200000001`, password=`petugas123`
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM users WHERE phone = ? AND is_active = 1", (data.phone,))
        user = await cursor.fetchone()

    if not user or not verify_password(data.password, user["password_hash"]):
        raise HTTPException(401, "Nomor telepon atau password salah")

    token = create_jwt_token(user["id"], user["role"])

    return TokenResponse(
        access_token=token,
        role=user["role"],
        user_id=user["id"],
        full_name=user["full_name"],
    )


@app.get("/api/v1/auth/me", response_model=UserResponse, tags=["🔐 Autentikasi"])
async def get_me(user: dict = Depends(get_current_user)):
    """Lihat profil user yang sedang login."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM users WHERE id = ?", (user["id"],))
        row = await cursor.fetchone()

    return UserResponse(
        id=row["id"],
        phone=row["phone"],
        full_name=row["full_name"],
        role=row["role"],
        assigned_zone_id=row["assigned_zone_id"],
        province_name=row["province_name"],
        regency_name=row["regency_name"],
        district_name=row["district_name"],
        village_name=row["village_name"],
        full_address=row["full_address"],
        is_active=bool(row["is_active"]),
        created_at=row["created_at"],
    )


# ============================================================
# ADMIN ENDPOINTS (Management)
# ============================================================

@app.put("/api/v1/admin/users/{user_id}/promote", tags=["👑 Administrator"])
async def promote_user(
    user_id: int,
    update_data: UserUpdate,
    admin: dict = Depends(require_role("admin")),
):
    """
    Promote user menjadi 'petugas' dan assign wilayah tugas.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        
        # 1. Cek user exist
        cursor = await db.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        user = await cursor.fetchone()
        if not user:
            raise HTTPException(404, "User tidak ditemukan")

        update_fields = []
        params = []

        # Update role jika ada
        if update_data.role:
            update_fields.append("role = ?")
            params.append(update_data.role)
            
        # Update zone assignment jika ada
        if update_data.assigned_zone_id:
            update_fields.append("assigned_zone_id = ?")
            params.append(update_data.assigned_zone_id)

        # Update Wilayah jika ada
        if all([update_data.province_id, update_data.regency_id, update_data.district_id, update_data.village_id]):
            prov_name, city_name, dist_name, vill_name = await validate_region_hierarchy(
                update_data.province_id, update_data.regency_id, update_data.district_id, update_data.village_id
            )
            full_address = f"{vill_name}, {dist_name}, {city_name}, {prov_name}"
            
            update_fields.extend([
                "province_id = ?", "regency_id = ?", "district_id = ?", "village_id = ?",
                "province_name = ?", "regency_name = ?", "district_name = ?", "village_name = ?",
                "full_address = ?"
            ])
            params.extend([
                update_data.province_id, update_data.regency_id, update_data.district_id, update_data.village_id,
                prov_name, city_name, dist_name, vill_name,
                full_address
            ])

        if not update_fields:
            return {"message": "Tidak ada data yang diperbarui"}

        params.append(user_id)
        await db.execute(
            f"UPDATE users SET {', '.join(update_fields)}, updated_at = datetime('now') WHERE id = ?",
            tuple(params)
        )
        await db.commit()

    return {"message": f"User {user['phone']} berhasil diperbarui"}


@app.get("/api/v1/admin/users", response_model=List[UserResponse], tags=["👑 Administrator"])
async def list_users(
    province_id: Optional[str] = None,
    regency_id: Optional[str] = None,
    district_id: Optional[str] = None,
    village_id: Optional[str] = None,
    role: Optional[str] = None,
    admin: dict = Depends(require_role("admin")),
):
    """
    List semua user dengan filter wilayah dan role.
    """
    query = "SELECT * FROM users WHERE 1=1"
    params = []

    if province_id:
        query += " AND province_id = ?"
        params.append(province_id)
    if regency_id:
        query += " AND regency_id = ?"
        params.append(regency_id)
    if district_id:
        query += " AND district_id = ?"
        params.append(district_id)
    if village_id:
        query += " AND village_id = ?"
        params.append(village_id)
    if role:
        query += " AND role = ?"
        params.append(role)

    query += " ORDER BY created_at DESC"

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(query, tuple(params))
        rows = await cursor.fetchall()

    return [
        UserResponse(
            id=row["id"],
            phone=row["phone"],
            full_name=row["full_name"],
            role=row["role"],
            assigned_zone_id=row["assigned_zone_id"],
            province_name=row["province_name"],
            regency_name=row["regency_name"],
            district_name=row["district_name"],
            village_name=row["village_name"],
            full_address=row["full_address"],
            is_active=bool(row["is_active"]),
            created_at=row["created_at"],
        )
        for row in rows
    ]


@app.get("/api/v1/admin/petugas/by-region", tags=["👑 Administrator"])
async def get_petugas_coverage(
    admin: dict = Depends(require_role("admin")),
):
    """
    Cek statistik coverage petugas per wilayah.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        # Hitung petugas per kelurahan
        query = """
            SELECT 
                province_name, regency_name, district_name, village_name, 
                COUNT(*) as total_petugas
            FROM users 
            WHERE role = 'petugas'
            GROUP BY province_name, regency_name, district_name, village_name
            ORDER BY total_petugas DESC
        """
        cursor = await db.execute(query)
        rows = await cursor.fetchall()

    return [dict(row) for row in rows]


# ============================================================
# PETUGAS LAPANGAN ENDPOINTS
# ============================================================

@app.post("/api/v1/petugas/field-reports", response_model=FieldReportResponse,
          tags=["👷 Petugas Lapangan"])
async def create_field_report(
    data: FieldReportCreate,
    user: dict = Depends(require_role("petugas", "admin")),
):
    """
    Input data lapangan baru (khusus petugas/admin).

    Setelah data diinput, **AI akan otomatis mengolah** dan membuat
    ringkasan per lokasi yang bisa diakses chatbot.

    **Field wajib:** `location_name`, `disaster_type`
    **Field opsional:** `severity`, `water_level_cm`, `affected_people`, dll.
    """
    now = datetime.utcnow().isoformat()

    async with aiosqlite.connect(DB_PATH) as db:
        # VALIDASI HIERARKI WILAYAH (API EXTERNAL) & ENRICH DATA
        if data.province_id and data.regency_id and data.district_id and data.village_id:
            prov_name, city_name, dist_name, vill_name = await validate_region_hierarchy(
                data.province_id, data.regency_id, data.district_id, data.village_id
            )
            
            # Auto-fill nama wilayah dari API
            data.kelurahan = vill_name
            data.kecamatan = dist_name
            data.kota = city_name
            
            # Generate location_name yang akurat
            # Format: "Kelurahan, Kecamatan, Kota, Provinsi"
            data.location_name = f"{vill_name}, {dist_name}, {city_name}, {prov_name}"
            
        else:
             raise HTTPException(400, "Data wilayah (province, regency, district, village) harus lengkap")

        cursor = await db.execute(
            """INSERT INTO field_reports
               (petugas_id, zone_id, province_id, regency_id, district_id, village_id, location_name, kelurahan, kecamatan, kota,
                lat, lng, disaster_type, severity, water_level_cm, affected_people,
                road_accessible, needs_evacuation, description, photo_url, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (user["id"], data.zone_id, data.province_id, data.regency_id, data.district_id, data.village_id, 
             data.location_name, data.kelurahan, data.kecamatan,
             data.kota, data.lat, data.lng, data.disaster_type, data.severity,
             data.water_level_cm, data.affected_people,
             1 if data.road_accessible else 0, 1 if data.needs_evacuation else 0,
             data.description, data.photo_url, now, now),
        )
        await db.commit()
        report_id = cursor.lastrowid

    # Trigger AI processing
    await process_ai_summary(data.location_name)

    # Fetch the created report
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM field_reports WHERE id = ?", (report_id,))
        r = await cursor.fetchone()

    return FieldReportResponse(
        id=r["id"], petugas_id=r["petugas_id"], petugas_name=user["full_name"],
        zone_id=r["zone_id"], location_name=r["location_name"],
        kelurahan=r["kelurahan"], kecamatan=r["kecamatan"], kota=r["kota"],
        lat=r["lat"], lng=r["lng"], disaster_type=r["disaster_type"],
        severity=r["severity"], water_level_cm=r["water_level_cm"],
        affected_people=r["affected_people"],
        road_accessible=bool(r["road_accessible"]),
        needs_evacuation=bool(r["needs_evacuation"]),
        description=r["description"], photo_url=r["photo_url"],
        status=r["status"], created_at=r["created_at"], updated_at=r["updated_at"],
    )


@app.get("/api/v1/petugas/field-reports", response_model=List[FieldReportResponse],
         tags=["👷 Petugas Lapangan"])
async def list_field_reports(
    location_name: Optional[str] = Query(None, description="Filter by nama lokasi"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filter: active, resolved, outdated"),
    disaster_type: Optional[str] = Query(None, description="Filter: flood, landslide, dll"),
    user: dict = Depends(require_role("petugas", "admin")),
):
    """
    Daftar laporan petugas lapangan.

    Petugas hanya melihat laporannya sendiri. Admin melihat semua.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row

        query = "SELECT fr.*, u.full_name as petugas_name FROM field_reports fr LEFT JOIN users u ON fr.petugas_id = u.id WHERE 1=1"
        params = []

        # Petugas hanya lihat miliknya, admin lihat semua
        if user["role"] == "petugas":
            query += " AND fr.petugas_id = ?"
            params.append(user["id"])

        if location_name:
            query += " AND fr.location_name LIKE ?"
            params.append(f"%{location_name}%")
        if status_filter:
            query += " AND fr.status = ?"
            params.append(status_filter)
        if disaster_type:
            query += " AND fr.disaster_type = ?"
            params.append(disaster_type)

        query += " ORDER BY fr.created_at DESC"

        cursor = await db.execute(query, params)
        rows = await cursor.fetchall()

    return [
        FieldReportResponse(
            id=r["id"], petugas_id=r["petugas_id"], petugas_name=r["petugas_name"],
            zone_id=r["zone_id"], location_name=r["location_name"],
            kelurahan=r["kelurahan"], kecamatan=r["kecamatan"], kota=r["kota"],
            lat=r["lat"], lng=r["lng"], disaster_type=r["disaster_type"],
            severity=r["severity"], water_level_cm=r["water_level_cm"],
            affected_people=r["affected_people"],
            road_accessible=bool(r["road_accessible"]),
            needs_evacuation=bool(r["needs_evacuation"]),
            description=r["description"], photo_url=r["photo_url"],
            status=r["status"], created_at=r["created_at"], updated_at=r["updated_at"],
        )
        for r in rows
    ]


@app.get("/api/v1/petugas/field-reports/{report_id}", response_model=FieldReportResponse,
         tags=["👷 Petugas Lapangan"])
async def get_field_report(
    report_id: int,
    user: dict = Depends(require_role("petugas", "admin")),
):
    """Detail satu laporan petugas."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT fr.*, u.full_name as petugas_name FROM field_reports fr LEFT JOIN users u ON fr.petugas_id = u.id WHERE fr.id = ?",
            (report_id,),
        )
        r = await cursor.fetchone()

    if not r:
        raise HTTPException(404, "Laporan tidak ditemukan")

    # Petugas hanya bisa lihat miliknya
    if user["role"] == "petugas" and r["petugas_id"] != user["id"]:
        raise HTTPException(403, "Anda tidak memiliki akses ke laporan ini")

    return FieldReportResponse(
        id=r["id"], petugas_id=r["petugas_id"], petugas_name=r["petugas_name"],
        zone_id=r["zone_id"], location_name=r["location_name"],
        kelurahan=r["kelurahan"], kecamatan=r["kecamatan"], kota=r["kota"],
        lat=r["lat"], lng=r["lng"], disaster_type=r["disaster_type"],
        severity=r["severity"], water_level_cm=r["water_level_cm"],
        affected_people=r["affected_people"],
        road_accessible=bool(r["road_accessible"]),
        needs_evacuation=bool(r["needs_evacuation"]),
        description=r["description"], photo_url=r["photo_url"],
        status=r["status"], created_at=r["created_at"], updated_at=r["updated_at"],
    )


@app.put("/api/v1/petugas/field-reports/{report_id}", response_model=FieldReportResponse,
         tags=["👷 Petugas Lapangan"])
async def update_field_report(
    report_id: int,
    data: FieldReportUpdate,
    user: dict = Depends(require_role("petugas", "admin")),
):
    """
    Update laporan petugas → **AI ringkasan akan diperbarui otomatis**.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM field_reports WHERE id = ?", (report_id,))
        existing = await cursor.fetchone()

        if not existing:
            raise HTTPException(404, "Laporan tidak ditemukan")
        if user["role"] == "petugas" and existing["petugas_id"] != user["id"]:
            raise HTTPException(403, "Anda tidak memiliki akses ke laporan ini")

        # Build update dynamically
        updates = []
        params = []
        update_data = data.model_dump(exclude_unset=True)

        for key, value in update_data.items():
            if key in ("road_accessible", "needs_evacuation"):
                value = 1 if value else 0
            updates.append(f"{key} = ?")
            params.append(value)

        if updates:
            updates.append("updated_at = ?")
            params.append(datetime.utcnow().isoformat())
            params.append(report_id)

            await db.execute(
                f"UPDATE field_reports SET {', '.join(updates)} WHERE id = ?",
                params,
            )
            await db.commit()

    # Trigger AI re-processing
    location_name = existing["location_name"]
    await process_ai_summary(location_name)

    # Return updated
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT fr.*, u.full_name as petugas_name FROM field_reports fr LEFT JOIN users u ON fr.petugas_id = u.id WHERE fr.id = ?",
            (report_id,),
        )
        r = await cursor.fetchone()

    return FieldReportResponse(
        id=r["id"], petugas_id=r["petugas_id"], petugas_name=r["petugas_name"],
        zone_id=r["zone_id"], location_name=r["location_name"],
        kelurahan=r["kelurahan"], kecamatan=r["kecamatan"], kota=r["kota"],
        lat=r["lat"], lng=r["lng"], disaster_type=r["disaster_type"],
        severity=r["severity"], water_level_cm=r["water_level_cm"],
        affected_people=r["affected_people"],
        road_accessible=bool(r["road_accessible"]),
        needs_evacuation=bool(r["needs_evacuation"]),
        description=r["description"], photo_url=r["photo_url"],
        status=r["status"], created_at=r["created_at"], updated_at=r["updated_at"],
    )


@app.delete("/api/v1/petugas/field-reports/{report_id}", tags=["👷 Petugas Lapangan"])
async def delete_field_report(
    report_id: int,
    user: dict = Depends(require_role("petugas", "admin")),
):
    """
    Hapus laporan → **AI ringkasan akan diperbarui otomatis**.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM field_reports WHERE id = ?", (report_id,))
        existing = await cursor.fetchone()

        if not existing:
            raise HTTPException(404, "Laporan tidak ditemukan")
        if user["role"] == "petugas" and existing["petugas_id"] != user["id"]:
            raise HTTPException(403, "Anda tidak memiliki akses ke laporan ini")

        await db.execute("DELETE FROM field_reports WHERE id = ?", (report_id,))
        await db.commit()

    # Trigger AI re-processing
    await process_ai_summary(existing["location_name"])

    return {"message": "Laporan berhasil dihapus", "id": report_id}


@app.get("/api/v1/petugas/my-zone", tags=["👷 Petugas Lapangan"])
async def get_my_zone(
    user: dict = Depends(require_role("petugas", "admin")),
):
    """Lihat zona yang ditugaskan ke petugas ini."""
    zone_id = user.get("assigned_zone_id")
    if not zone_id:
        return {"message": "Belum ada zona yang ditugaskan", "zone": None}

    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM zones WHERE id = ?", (zone_id,))
        zone = await cursor.fetchone()

    if not zone:
        return {"message": "Zona tidak ditemukan", "zone": None}

    return {
        "message": "Zona berhasil ditemukan",
        "zone": {
            "id": zone["id"],
            "name": zone["name"],
            "description": zone["description"],
            "disaster_type": zone["disaster_type"],
            "risk_level": zone["risk_level"],
            "kelurahan": zone["kelurahan"],
            "kecamatan": zone["kecamatan"],
            "kota": zone["kota"],
        },
    }


# ============================================================
# AI SUMMARIES ENDPOINTS (Publik)
# ============================================================

@app.get("/api/v1/ai-summaries", response_model=List[AISummaryResponse],
         tags=["📊 Ringkasan AI"])
async def list_ai_summaries():
    """
    Daftar semua ringkasan AI yang sudah di-generate.

    Ringkasan ini dibuat otomatis setiap kali petugas menginput data.
    Publik — tidak perlu login.
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM ai_summaries ORDER BY risk_level DESC, updated_at DESC")
        rows = await cursor.fetchall()

    results = []
    for s in rows:
        kf = []
        recs = []
        try:
            kf = json.loads(s["key_findings"]) if s["key_findings"] else []
        except (json.JSONDecodeError, TypeError):
            pass
        try:
            recs = json.loads(s["recommendations"]) if s["recommendations"] else []
        except (json.JSONDecodeError, TypeError):
            pass

        results.append(AISummaryResponse(
            id=s["id"],
            location_name=s["location_name"],
            zone_id=s["zone_id"],
            kelurahan=s["kelurahan"],
            kecamatan=s["kecamatan"],
            kota=s["kota"],
            summary_text=s["summary_text"],
            risk_level=s["risk_level"],
            current_status=s["current_status"],
            key_findings=kf,
            recommendations=recs,
            total_reports=s["total_reports"],
            last_report_at=s["last_report_at"],
            updated_at=s["updated_at"],
        ))

    return results


@app.get("/api/v1/ai-summaries/{location}", response_model=AISummaryResponse,
         tags=["📊 Ringkasan AI"])
async def get_ai_summary(location: str):
    """
    Ringkasan AI untuk satu lokasi spesifik.

    **Contoh:** `/api/v1/ai-summaries/Kampung%20Melayu`
    """
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM ai_summaries WHERE LOWER(location_name) = LOWER(?) OR LOWER(kelurahan) = LOWER(?)",
            (location, location),
        )
        s = await cursor.fetchone()

    if not s:
        raise HTTPException(404, f"Belum ada data petugas untuk lokasi '{location}'")

    kf = []
    recs = []
    try:
        kf = json.loads(s["key_findings"]) if s["key_findings"] else []
    except (json.JSONDecodeError, TypeError):
        pass
    try:
        recs = json.loads(s["recommendations"]) if s["recommendations"] else []
    except (json.JSONDecodeError, TypeError):
        pass

    return AISummaryResponse(
        id=s["id"],
        location_name=s["location_name"],
        zone_id=s["zone_id"],
        kelurahan=s["kelurahan"],
        kecamatan=s["kecamatan"],
        kota=s["kota"],
        summary_text=s["summary_text"],
        risk_level=s["risk_level"],
        current_status=s["current_status"],
        key_findings=kf,
        recommendations=recs,
        total_reports=s["total_reports"],
        last_report_at=s["last_report_at"],
        updated_at=s["updated_at"],
    )


# ============================================================
# RUN SERVER
# ============================================================

if __name__ == "__main__":
    import uvicorn
    import sys
    import io

    # Fix Windows console encoding
    if sys.platform == "win32":
        try:
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
            sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
        except Exception:
            pass

    print("=" * 60)
    print("DISASTER PREPAREDNESS API v3.0.0")
    print("Data: BMKG + PetaBencana.id + Petugas Lapangan (REAL-TIME)")
    print("Features: Role Petugas + AI Pre-Processing")
    print("Database: SQLite")
    print("Docs: http://localhost:8000/docs")
    print("=" * 60)

    uvicorn.run(app, host="0.0.0.0", port=8000)
