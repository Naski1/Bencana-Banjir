"""
Chatbot routes - NLP-powered disaster assistance
"""
from datetime import datetime
from typing import Dict, Any, Optional, List

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_

from app.core.database import get_db
from app.core.security import get_current_user_id
from app.models.ai_summary import AISummary
from app.services.bmkg_service import fetch_latest_earthquake


class VoiceMessage(BaseModel):
    """Voice message input placeholder"""
    audio_b64: str = Field(..., description="Base64 encoded audio data")


router = APIRouter(prefix="/chatbot", tags=["Chatbot"])


class ChatMessage(BaseModel):
    """Incoming chat message"""
    message: str = Field(..., min_length=1, max_length=2000)
    context: Optional[Dict[str, Any]] = None


class ChatResponse(BaseModel):
    """Chatbot response"""
    response: str
    intent: str
    confidence: float
    actions: List[Dict[str, Any]] = []
    suggestions: List[str] = []
    timestamp: datetime


# Predefined intents and responses
EMERGENCY_INTENTS = {
    "banjir": {
        "keywords": ["banjir", "air", "genangan", "terendam", "kebanjiran"],
        "response": """🌊 **Panduan Keselamatan Banjir:**
1. **Matikan listrik** jika air mulai masuk rumah
2. **Evakuasi** ke tempat lebih tinggi jika air terus naik
📞 BNPB: 117""",
        "suggestions": ["Cari rute evakuasi", "Laporkan kondisi"]
    },
    "location_query": {
        "keywords": ["kondisi", "situasi", "daerah", "wilayah", "gimana", "bagaimana", "update"],
        "response": "Mohon maaf, saya tidak menemukan informasi ringkasan AI untuk lokasi tersebut. Apakah Anda ingin melaporkan kejadian?",
        "suggestions": ["Laporkan kondisi", "Info banjir Jakarta"]
    }
}


def classify_intent(message: str) -> tuple:
    """Simple rule-based intent classification"""
    message_lower = message.lower()
    
    # Check for location query indicators FIRST
    is_loc_q = any(k in message_lower for k in EMERGENCY_INTENTS["location_query"]["keywords"])
    
    for intent, data in EMERGENCY_INTENTS.items():
        for keyword in data["keywords"]:
            if keyword in message_lower:
                return intent, 0.85
    
    if is_loc_q:
        return "location_query", 0.70
                
    return "general", 0.5


async def find_location_summary(db: AsyncSession, message: str) -> Optional[dict]:
    """Cari ringkasan AI berdasarkan nama lokasi yang disebutkan user"""
    message_lower = message.lower()
    
    # 1. Fetch all summaries to check against message
    # In a large DB, this should be optimized with FTS (Full Text Search) or ElasticSearch
    # but for this scale, iterating is fine and allows flexible matching
    stmt = select(AISummary).order_by(desc(AISummary.updated_at))
    result = await db.execute(stmt)
    summaries = result.scalars().all()
    
    for s in summaries:
        search_candidates = []
        if s.kelurahan: search_candidates.append(s.kelurahan)
        if s.kecamatan: search_candidates.append(s.kecamatan)
        if s.kota: search_candidates.append(s.kota)
        
        if s.location_name:
            parts = [p.strip() for p in s.location_name.split(",")]
            search_candidates.extend(parts)
            
        for candidate in search_candidates:
            if candidate and len(candidate) > 3 and candidate.lower() in message_lower:
                return {
                    "summary_text": s.summary_text,
                    "risk_level": s.risk_level,
                    "current_status": s.current_status,
                    "recommendations": s.recommendations,
                    "last_report_at": s.last_report_at
                }
    return None


@router.post("/message", response_model=ChatResponse)
async def chat_message(
    chat: ChatMessage,
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db)
):
    """
    Send a message to the disaster assistance chatbot.
    """
    # 1. Cek apakah user menyebut lokasi yang sudah ada data petugas
    location_data = await find_location_summary(db, chat.message)

    if location_data:
        # User menanyakan lokasi spesifik yang sudah ada datanya
        summary_text = location_data["summary_text"]
        risk_level = location_data["risk_level"]
        # current_status = location_data.get("current_status", "waspada")
        last_report = location_data.get("last_report_at", "")

        # Tambahkan info waktu
        time_info = ""
        if last_report:
            if isinstance(last_report, datetime):
                last_report = last_report.strftime("%d %b %H:%M")
            time_info = f"\n\n🕐 *Data terakhir diperbarui: {last_report}*"

        # Tambahkan rekomendasi
        recs = location_data.get("recommendations", [])
        rec_text = ""
        if recs:
            rec_text = "\n\n💡 **Rekomendasi:**\n" + "\n".join(f"- {r}" for r in recs)

        response_text = f"{summary_text}{time_info}{rec_text}"

        suggestions = ["Cari posko evakuasi", "Panduan banjir", "Lihat semua ringkasan"]
        if risk_level and risk_level >= 3:
            suggestions.insert(0, "Cari rute evakuasi")

        return ChatResponse(
            response=response_text,
            intent="location_report",
            confidence=0.95,
            suggestions=suggestions,
            timestamp=datetime.utcnow(),
        )

    # 2. Fallback ke intent classification standar
    intent, confidence = classify_intent(chat.message)
    
    if intent in EMERGENCY_INTENTS:
        data = EMERGENCY_INTENTS[intent]
        response_text = data["response"]
        
        # Enrich with real earthquake data if asking about gempa
        if intent == "gempa":
            try:
                eq = await fetch_latest_earthquake()
                if eq:
                    response_text += (
                        f"\n\n📊 **Data Gempa Terkini (BMKG):**\n"
                        f"- Magnitude: M{eq.get('magnitude', '?')}\n"
                        f"- Lokasi: {eq.get('wilayah', '?')}\n"
                        f"- Waktu: {eq.get('tanggal', '?')} {eq.get('jam', '?')}\n"
                        f"- Potensi: {eq.get('potensi', 'Tidak berpotensi tsunami')}"
                    )
            except Exception:
                pass

        # Enrich banjir intent with petugas data summary
        if intent == "banjir":
             # Fetch top risk summaries
             stmt = select(AISummary).order_by(desc(AISummary.risk_level)).limit(3)
             result = await db.execute(stmt)
             top_summaries = result.scalars().all()
             
             if top_summaries:
                response_text += "\n\n📋 **Data Terkini dari Petugas Lapangan:**"
                for s in top_summaries:
                    status_emoji = {"darurat": "🔴", "siaga": "🟠", "waspada": "🟡", "aman": "🟢"}
                    # status is map 1..4, retrieve by risk_level or current_status
                    # current_status string e.g. "waspada"
                    emoji = status_emoji.get(s.current_status, "⚪")
                    response_text += f"\n- {emoji} {s.location_name}: {s.current_status.upper()} (Risk {s.risk_level}/5)"
                response_text += "\n\n💬 Tanyakan nama lokasi spesifik untuk detail lebih lanjut!"

        return ChatResponse(
            response=response_text,
            intent=intent,
            confidence=confidence,
            suggestions=data.get("suggestions", []),
            timestamp=datetime.utcnow()
        )
    
    # Default
    return ChatResponse(
        response="""Halo! Saya asisten kesiapsiagaan bencana dengan **data real-time**. 🚨

Saya bisa membantu dengan:
- 🌊 Panduan saat **banjir** + status banjir terkini
- 🏚️ Panduan saat **gempa** + data gempa dari BMKG
- 🏃 Informasi **evakuasi** & posko terdekat
- 📊 Tanyakan **kondisi lokasi** (misal: "kondisi Kampung Melayu")

Ketik topik atau nama lokasi yang Anda butuhkan!""",
        intent="general",
        confidence=0.5,
        suggestions=["Panduan banjir", "Info gempa terkini", "Kondisi Kampung Melayu", "Cari posko evakuasi"],
        timestamp=datetime.utcnow()
    )


@router.post("/voice", response_model=ChatResponse)
async def voice_message(
    voice: VoiceMessage,
    user_id: str = Depends(get_current_user_id)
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
