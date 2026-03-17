from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, desc, asc
from app.models.field_report import FieldReport
from app.models.ai_summary import AISummary
import json

SEVERITY_MAP = {"minor": 1, "moderate": 2, "severe": 3, "extreme": 4}
STATUS_MAP = {1: "aman", 2: "waspada", 3: "siaga", 4: "darurat"}
DISASTER_LABELS = {
    "flood": "Banjir", "landslide": "Tanah Longsor", "earthquake": "Gempa Bumi",
    "fire": "Kebakaran", "tsunami": "Tsunami", "other": "Bencana Lainnya",
}

class AIService:
    @staticmethod
    async def process_location_summary(db: AsyncSession, location_name: str):
        """
        Proses semua field_reports aktif untuk satu lokasi → buat ringkasan AI.
        """
        # Get active reports for location
        stmt = select(FieldReport).where(
            FieldReport.location_name == location_name,
            FieldReport.status == 'active'
        ).order_by(desc(FieldReport.created_at))
        
        result = await db.execute(stmt)
        reports = result.scalars().all()
        
        if not reports:
            # No active reports, delete old summary
            await db.execute(delete(AISummary).where(AISummary.location_name == location_name))
            await db.commit()
            return

        # Metrics
        total = len(reports)
        latest = reports[0]
        
        # Location info from latest report
        kelurahan = latest.kelurahan
        kecamatan = latest.kecamatan
        kota = latest.kota
        zone_id = latest.zone_id
        disaster_type = latest.disaster_type

        # Calc severity
        severity_scores = [SEVERITY_MAP.get(r.severity, 2) for r in reports]
        avg_severity = sum(severity_scores) / len(severity_scores)

        # Risk Level
        if avg_severity >= 3.5: risk_level = 5
        elif avg_severity >= 3.0: risk_level = 4
        elif avg_severity >= 2.0: risk_level = 3
        elif avg_severity >= 1.5: risk_level = 2
        else: risk_level = 1

        current_status = STATUS_MAP.get(min(risk_level, 4), "waspada")
        
        # Stats
        water_levels = [r.water_level_cm for r in reports if r.water_level_cm is not None]
        avg_water = round(sum(water_levels) / len(water_levels)) if water_levels else None

        affected_counts = [r.affected_people for r in reports if r.affected_people is not None]
        total_affected = sum(affected_counts) if affected_counts else 0

        road_blocked = any(not r.road_accessible for r in reports)
        evac_needed = any(r.needs_evacuation for r in reports)
        
        disaster_label = DISASTER_LABELS.get(disaster_type, disaster_type)
        
        # Generate Summary Text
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

        if latest.description:
            summary_parts.append(f"\n**Laporan Terbaru:** {latest.description}")

        summary_text = "\n".join(summary_parts)

        # Key Findings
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

        # Recommendations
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

        # Upsert AI Summary
        # Check if exists
        if not summary:
            summary = AISummary(location_name=location_name)
            db.add(summary)
        
        summary.zone_id = zone_id
        summary.kelurahan = kelurahan
        summary.kecamatan = kecamatan
        summary.kota = kota
        summary.summary_text = summary_text
        summary.risk_level = risk_level
        summary.current_status = current_status
        summary.key_findings = key_findings
        summary.recommendations = recommendations
        summary.total_reports = total
        # Determine last_report_at as datetime or string? Model says DateTime for last_report_at? 
        # Checking ai_summary.py: last_report_at is Mapped[Optional[datetime]]
        # FieldReport.created_at is Mapped[datetime]
        summary.last_report_at = latest.created_at 
        summary.updated_at = datetime.utcnow()

        await db.commit()

    @staticmethod
    async def generate_rag_response(user_message: str, context_data: str) -> str:
        """
        Generate a response using Google Gemini LLM based on provided context.
        """
        import os
        import google.generativeai as genai
        
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            return "Sistem AI tidak terkonfigurasi. Silakan laporkan ini ke admin (GEMINI_API_KEY missing)."
            
        genai.configure(api_key=api_key)
        
        # We use gemini-1.5-flash as it's typically faster for chat applications
        model = genai.GenerativeModel('gemini-1.5-flash')
        
        prompt = f"""
Anda adalah AquaSentinel AI, asisten siaga bencana banjir yang informatif, ramah, dan cepat tanggap.
Tugas Anda adalah memandu pengguna mencari jalur evakuasi, posko, dan memberikan informasi status banjir terkini.

Berikut adalah KONTEKS DATA REAL-TIME saat ini yang valid:
---
{context_data}
---

PERTANYAAN PENGGUNA:
"{user_message}"

INSTRUKSI JAWABAN:
1. Jawablah langsung pertanyaan pengguna berdasarkan KONTEKS DATA di atas.
2. Jika pengguna mencari posko evakuasi/mengungsi, sebutkan nama posko terdekat dari data yang ada, jaraknya, dan sisa kapasitas.
3. Berikan rute atau petunjuk arah sederhana jika tersedia dalam data.
4. Jika tidak ada posko atau laporan di dekat pengguna, sampaikan bahwa situasi saat ini terpantau aman, namun tetap waspada.
5. Gunakan bahasa Indonesia yang baik, sopan, dan jelas serta tambahkan emoji yang relevan.
6. JANGAN mengarang nama posko atau data lokasi yang tidak ada di KONTEKS DATA.

Jawaban:
"""
        try:
            response = model.generate_content(prompt)
            return response.text.strip()
        except Exception as e:
            print(f"❌ Gemini AI Error: {e}")
            return "Maaf, saya sedang mengalami kendala saat memproses jawaban (AI Error). Silakan hubungi nomor darurat 117 jika butuh bantuan cepat."

