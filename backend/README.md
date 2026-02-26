s

### Prasyarat
- Docker & Docker Compose
- Python 3.11+ (untuk development lokal)

### Menjalankan dengan Docker

```bash
# Clone dan masuk ke direktori
cd backend

# Copy environment file
cp .env.example .env

# Jalankan semua services
docker-compose up -d

# Cek status
docker-compose ps
```

API tersedia di: http://localhost:8000

### Menjalankan Lokal (Development)

```bash
# Buat virtual environment
python -m venv venv
venv\Scripts\activate  # Windows
# source venv/bin/activate  # Linux/Mac

# Install dependencies
pip install -r requirements.txt

# Copy environment file
cp .env.example .env

# Jalankan server
uvicorn app.main:app --reload --port 8000
```

## 📚 API Documentation

Setelah server berjalan, akses:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

### Endpoint Utama

| Endpoint | Deskripsi |
|----------|-----------|
| `POST /api/v1/auth/register` | Registrasi user baru |
| `POST /api/v1/auth/login` | Login & dapatkan token |
| `GET /api/v1/zones/nearby` | Zona bencana terdekat |
| `GET /api/v1/alerts/active` | Peringatan aktif |
| `POST /api/v1/reports` | Buat laporan bencana |
| `POST /api/v1/chatbot/message` | Kirim pesan ke chatbot |
| `GET /api/v1/evacuation/shelters/nearby` | Shelter terdekat |

## 🔧 Konfigurasi

Edit file `.env`:

```env
# Database
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/disaster_db

# Security
SECRET_KEY=your-super-secret-key
JWT_SECRET_KEY=your-jwt-secret

# External APIs
BMKG_API_URL=https://data.bmkg.go.id
```

## 📁 Struktur Proyek

```
backend/
├── app/
│   ├── core/           # Config, database, security
│   ├── models/         # SQLAlchemy models
│   ├── schemas/        # Pydantic schemas
│   ├── routes/         # API endpoints
│   ├── services/       # Business logic, AI
│   └── main.py         # FastAPI entry point
├── database/
│   └── init_db.sql     # Database initialization
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

## 🔒 Standar Compliance

Sistem ini mengikuti standar internasional:
- **CAP** (Common Alerting Protocol) - Format peringatan
- **ISO 223** - Societal security
- **EDXL** - Emergency data exchange

## 🧪 Testing

```bash
# Jalankan tests
pytest tests/ -v

# Dengan coverage
pytest tests/ -v --cov=app --cov-report=html
```

## 🤝 Kontribusi

1. Fork repository
2. Buat branch fitur (`git checkout -b feature/AmazingFeature`)
3. Commit perubahan (`git commit -m 'Add AmazingFeature'`)
4. Push ke branch (`git push origin feature/AmazingFeature`)
5. Buat Pull Request

## 📝 License

MIT License - lihat file [LICENSE](LICENSE) untuk detail.

---

**Built with ❤️ for disaster preparedness in Indonesia**
