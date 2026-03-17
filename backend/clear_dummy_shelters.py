"""
Script untuk menghapus data shelter dummy dan hanya menyisakan data yang di-input petugas.
Jalankan sekali saja: python clear_dummy_shelters.py
"""
import asyncio
import sys
sys.path.insert(0, ".")

from sqlalchemy import delete
from app.core.database import async_session_maker
from app.models.shelter import Shelter


async def clear_shelters():
    async with async_session_maker() as db:
        # Hapus SEMUA shelter (karena semuanya masih dummy seed data)
        result = await db.execute(delete(Shelter))
        await db.commit()
        print(f"Berhasil menghapus {result.rowcount} shelter dummy dari database.")
        print("Sekarang data shelter kosong - hanya akan terisi dari input petugas.")


if __name__ == "__main__":
    asyncio.run(clear_shelters())
