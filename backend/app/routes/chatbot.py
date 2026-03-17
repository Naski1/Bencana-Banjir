"""
Chatbot routes - NLP-powered disaster assistance
"""
from datetime import datetime
from typing import Dict, Any, Optional, List

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, desc

from app.core.database import get_db
from app.models.ai_summary import AISummary
from app.models.shelter import Shelter
from app.services.bmkg_service import fetch_latest_earthquake
from app.services.ai_service import AIService
from geopy.distance import geodesic


class VoiceMessage(BaseModel):
    """Voice message input placeholder"""
    audio_b64: str = Field(..., description="Base64 encoded audio data")


router = APIRouter(prefix="/chatbot", tags=["Chatbot"])


class ChatMessage(BaseModel):
    """Incoming chat message"""
    message: str = Field(..., min_length=1, max_length=2000)
    lat: Optional[float] = None
    lng: Optional[float] = None
    context: Optional[Dict[str, Any]] = None


class ChatResponse(BaseModel):
    """Chatbot response"""
    response: str
    intent: str
    confidence: float
    actions: List[Dict[str, Any]] = []
    suggestions: List[str] = []
    timestamp: datetime


# ===== INTENT DEFINITIONS =====
# Ordered by PRIORITY — specific action intents first, general topic intents last.
# classify_intent checks these in order, so "lapor banjir" matches "lapor" (not "banjir").

INTENT_LIST = [
    # --- HIGH PRIORITY: User wants to DO something ---
    {
        "name": "lapor",
        "keywords": ["lapor", "laporkan", "laporin", "report", "kirim laporan", "mau lapor"],
        "response": (
            "📝 PANDUAN MELAPOR BENCANA\n"
            "\nUntuk melaporkan kejadian bencana, silakan:\n"
            "1. Buka menu Laporan di aplikasi.\n"
            "2. Pilih jenis bencana (banjir, longsor, dll).\n"
            "3. Lampirkan foto kondisi terkini.\n"
            "4. Kirim lokasi Anda agar petugas bisa merespons.\n"
            "\n📞 Jika darurat, hubungi BNPB: 117 atau BPBD setempat."
        ),
        "suggestions": ["Info banjir", "Cari posko evakuasi"],
    },
    {
        "name": "shelter",
        "keywords": ["posko", "shelter", "evakuasi", "mengungsi", "tempat aman", "pengungsian", "cari posko"],
        "response": "",  # handled dynamically in chat_message
        "suggestions": ["Info banjir", "Panduan keselamatan"],
    },
    {
        "name": "mitigasi",
        "keywords": ["panduan", "tips", "cara", "keselamatan", "mitigasi", "selamat", "apa yang harus"],
        "response": (
            "🛡️ PANDUAN KESELAMATAN BANJIR\n"
            "\n1. Matikan aliran listrik segera jika air mulai masuk.\n"
            "2. Pindah ke lantai atas atau tempat yang lebih tinggi.\n"
            "3. Siapkan tas siaga berisi dokumen penting, obat, dan makanan.\n"
            "4. Jangan menerobos genangan air yang deras.\n"
            "5. Pantau informasi dari petugas dan media resmi.\n"
            "\n📞 Kontak Darurat: BNPB 117 | PMI 021-7992325"
        ),
        "suggestions": ["Cari posko evakuasi", "Info banjir"],
    },
    {
        "name": "kontak",
        "keywords": ["kontak", "telepon", "hubungi", "nomor", "darurat", "hotline"],
        "response": (
            "📞 KONTAK DARURAT BENCANA\n"
            "\n- BNPB: 117\n"
            "- BPBD Jawa Timur: (031) 8292256\n"
            "- PMI: 021-7992325\n"
            "- SAR/Basarnas: 115\n"
            "- Ambulans: 118 / 119\n"
            "- PLN: 123\n"
            "\nHubungi nomor di atas jika Anda dalam keadaan darurat."
        ),
        "suggestions": ["Info banjir", "Cari posko evakuasi"],
    },
    # --- MEDIUM PRIORITY: User asks about a topic ---
    {
        "name": "banjir",
        "keywords": ["banjir", "genangan", "terendam", "kebanjiran", "info banjir"],
        "response": "",  # handled dynamically in chat_message
        "suggestions": ["Cari posko evakuasi", "Panduan keselamatan"],
    },
    {
        "name": "gempa",
        "keywords": ["gempa", "earthquake", "guncangan"],
        "response": "",  # handled dynamically in chat_message
        "suggestions": ["Panduan keselamatan", "Kontak darurat"],
    },
    {
        "name": "location_query",
        "keywords": ["kondisi", "situasi", "gimana", "bagaimana", "update", "status"],
        "response": "Saya belum punya ringkasan untuk lokasi tersebut. Apakah ada kejadian yang ingin Anda laporkan?",
        "suggestions": ["Lapor kondisi", "Info banjir"],
    },
    # --- LOW PRIORITY: Greeting ---
    {
        "name": "salam",
        "keywords": ["halo", "hai", "hi", "hello", "selamat pagi", "selamat siang", "selamat sore", "selamat malam", "assalamualaikum"],
        "response": (
            "Halo! Saya asisten AI AquaSentinel. 😊\n"
            "\nAda yang bisa saya bantu? Misalnya:\n"
            '- "Info banjir hari ini"\n'
            '- "Cari posko evakuasi"\n'
            '- "Panduan keselamatan banjir"\n'
            '- "Lapor banjir"'
        ),
        "suggestions": ["Info banjir", "Cari posko evakuasi", "Panduan keselamatan"],
    },
]

# Build a dict for quick lookup by name
INTENT_MAP = {i["name"]: i for i in INTENT_LIST}


def classify_intent(message: str) -> tuple:
    """Priority-based intent classification.
    
    Checks intents in order of INTENT_LIST so that action intents
    (lapor, shelter, mitigasi) are matched before generic topic intents
    (banjir, gempa).  This prevents "lapor banjir" from matching "banjir".
    """
    message_lower = message.lower()

    for intent_def in INTENT_LIST:
        for keyword in intent_def["keywords"]:
            if keyword in message_lower:
                return intent_def["name"], 0.85

    return "general", 0.5


def clean_location_name(text: str) -> str:
    """Simplify technical location names for common users"""
    if not text: return ""
    # Simplify names like "KEDAUNG KALI ANGKE, CENGKARENG..." -> "Kedaung Kali Angke"
    main_name = text.split(',')[0].strip()
    return main_name.title()


async def find_location_summary(db: AsyncSession, message: str) -> Optional[dict]:
    """Cari ringkasan AI berdasarkan nama lokasi yang disebutkan user"""
    message_lower = message.lower()
    
    stmt = select(AISummary).order_by(desc(AISummary.updated_at))
    result = await db.execute(stmt)
    summaries = result.scalars().all()
    
    for s in summaries:
        search_candidates = []
        if s.location_name:
            parts = [p.strip().lower() for p in s.location_name.split(",")]
            search_candidates.extend(parts)
            # Add segments to handle partial matches like "Kedaung"
            for p in parts:
                search_candidates.extend(p.split())
        
        if any(c in message_lower for c in search_candidates if len(c) > 3):
            return {
                "name": clean_location_name(s.location_name),
                "summary": s.summary_text,
                "status": s.current_status,
                "risk": s.risk_level,
                "address": f"Desa {s.kelurahan or '-'}, Kecamatan {s.kecamatan or '-'}, {s.kota or '-'}"
            }
    return None


@router.post("/message", response_model=ChatResponse)
async def chat_message(
    chat: ChatMessage,
    db: AsyncSession = Depends(get_db)
):
    """
    Send a message to the disaster assistance chatbot.
    """
    # 1. Cek apakah user menyebut lokasi spesifik
    location_data = await find_location_summary(db, chat.message)

    if location_data:
        status_text = location_data["status"].upper() if location_data["status"] else "AMAN"
        status_emoji = {"darurat": "🔴", "siaga": "🟠", "waspada": "🟡", "aman": "🟢"}
        emoji = status_emoji.get(location_data["status"], "⚪")
        
        response_text = (
            f"📢 LAPORAN INFORMASI BENCANA\n"
            f"\n📍 Lokasi Terdampak"
            f"\n- Daerah: {location_data['name']}"
            f"\n- Alamat: {location_data['address']}"
            f"\n"
            f"\n⚠️ Status Bencana"
            f"\n{emoji} {status_text}"
            f"\n"
            f"\n📊 Informasi Tambahan"
            f"\n- Jenis Bencana: Banjir"
            f"\n- Ringkasan: {location_data['summary']}"
            f"\n"
            f"\n🕒 Update Terakhir"
            f"\nData diperbarui sesuai laporan lapangan terkini."
        )
        
        return ChatResponse(
            response=response_text,
            intent="location_report",
            confidence=0.95,
            suggestions=["Posko evakuasi terdekat", "Panduan keselamatan"],
            timestamp=datetime.utcnow(),
        )

    # 2. Intent classification standar
    intent, confidence = classify_intent(chat.message)
    intent_def = INTENT_MAP.get(intent)

    # --- Intent with static response (lapor, mitigasi, kontak, salam, location_query) ---
    static_intents = {"lapor", "mitigasi", "kontak", "salam", "location_query"}
    if intent in static_intents and intent_def:
        return ChatResponse(
            response=intent_def["response"],
            intent=intent,
            confidence=confidence,
            suggestions=intent_def["suggestions"],
            timestamp=datetime.utcnow()
        )
    
    # --- Integration with Gemini RAG ---
    # Fetch active shelters
    stmt = select(Shelter).where(Shelter.is_open == True)
    result = await db.execute(stmt)
    shelters = result.scalars().all()
    
    # Fetch top high-risk areas
    stmt_risk = select(AISummary).order_by(desc(AISummary.risk_level)).limit(3)
    res_risk = await db.execute(stmt_risk)
    risks = res_risk.scalars().all()
    
    context_lines = []
    
    if chat.lat and chat.lng:
        context_lines.append(f"[INFO PENGGUNA] Lokasi Pengguna: Latitude {chat.lat}, Longitude {chat.lng}.")
        
        # Sort shelters by distance
        shelter_distances = []
        for s in shelters:
            if s.lat and s.lng:
                dist_km = geodesic((chat.lat, chat.lng), (s.lat, s.lng)).km
                shelter_distances.append((dist_km, s))
        
        shelter_distances.sort(key=lambda x: x[0])
        nearest = shelter_distances[:3]
        
        if nearest:
            context_lines.append("[INFO POSKO TERDEKAT]")
            for dist, s in nearest:
                available = s.capacity - (s.current_occupancy or 0)
                context_lines.append(f"- Posko {s.name} ({s.address}). Jarak: {dist:.1f} km. Kapasitas sisa: {available}/{s.capacity} orang.")
        else:
            context_lines.append("[INFO POSKO] Tidak ada data posko terdekat yang aktif.")
    else:
        context_lines.append("[INFO PENGGUNA] Lokasi Pengguna tidak diketahui. Tidak dapat menghitung jarak ke posko.")
        if shelters:
            context_lines.append(f"[INFO POSKO] Tersedia {len(shelters)} posko aktif. Contoh: {shelters[0].name}.")
            
    if risks:
        context_lines.append("[INFO STATUS BENCANA]")
        for r in risks:
            context_lines.append(f"- Wilayah {r.location_name}: Status {r.current_status}. Ringkasan: {r.summary_text}")
    else:
        context_lines.append("[INFO STATUS BENCANA] Saat ini tidak ada laporan bencana kritis.")

    context_data = "\n".join(context_lines)
    
    ai_response = await AIService.generate_rag_response(chat.message, context_data)

    return ChatResponse(
        response=ai_response,
        intent="general_rag",
        confidence=0.9,
        suggestions=["Info posko terdekat", "Panduan evakuasi"],
        timestamp=datetime.utcnow()
    )


@router.post("/voice", response_model=ChatResponse)
async def voice_message(
    voice: VoiceMessage
):
    """
    Send a voice message to the chatbot.
    
    The audio will be:
    1. Converted to text using speech-to-text
    2. Processed by the NLP chatbot
    3. Response returned as text
    
    Note: For MVP, this endpoint returns a placeholder.
    Full implementation requires speech-to-text integration.
    """
    # TODO: Implement speech-to-text
    # For MVP, return placeholder
    return ChatResponse(
        response="Maaf, fitur voice message sedang dalam pengembangan. Silakan ketik pesan Anda.",
        intent="voice_placeholder",
        confidence=1.0,
        actions=[],
        suggestions=["Ketik pesan", "Panduan bencana"],
        timestamp=datetime.utcnow()
    )
