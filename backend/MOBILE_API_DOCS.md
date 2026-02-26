# Mobile API Documentation - AquaSentinel

**Base URL**: `http://<your-backend-ip>:8000/api/v1`
**Auth Scheme**: Bearer Token (JWT)

---

## 🚀 Quick Start
1.  **Login** to get `access_token`.
2.  Include header in all valid requests:
    ```
    Authorization: Bearer <access_token>
    ```
3.  All coordinates are in **Decimal Degrees** (Lat: -7.xxx, Lng: 113.xxx).

---

## 1. Authentication

### Login
**POST** `/auth/login`
- **Content-Type**: `application/x-www-form-urlencoded`
- **Body**:
    - `username`: Phone number (e.g. `08123456789`)
    - `password`: User password
- **Response**:
    ```json
    {
      "access_token": "eyJhbG...",
      "token_type": "bearer",
      "refresh_token": "..."
    }
    ```

### Register (Warga)
**POST** `/auth/register`
- **Body**:
    ```json
    {
      "phone": "08123456789",
      "password": "securepassword",
      "full_name": "Budi Santoso",
      "province_id": "35",       // ID Provinsi (Jatim)
      "regency_id": "3513",      // ID Kab (Probolinggo)
      "district_id": "3513010",  // ID Kec
      "village_id": "3513010001" // ID Kel
    }
    ```

---

## 2. Core Features (Mobile First)

### 🚨 Check Flood Risk (Home Screen)
**GET** `/zones/nearby`
- **Query Params**:
    - `lat`: User latitude
    - `lng`: User longitude
    - `radius`: Search radius in km (default 10)
- **Response**: List of mixed objects (Zones, Reports, PetaBencana items).
    ```json
    [
      {
        "id": 101,
        "name": "Zona Merah Paiton",
        "risk_level": 5, // 1 (Low) - 5 (Extreme)
        "distance_km": 1.2,
        "disaster_type": "flood",
        "description": "Banjir setinggi 1 meter"
      }
    ]
    ```

### 📢 Submit Report (Lapor Bencana)
**POST** `/reports/`
- **Body**:
    ```json
    {
      "title": "Banjir di Depan Pasar",
      "description": "Air sudah masuk toko setinggi lutut",
      "type": "flood",
      "latitude": -7.7123,
      "longitude": 113.4567,
      "province_id": "35",
      "regency_id": "3513",
      "district_id": "3513010",
      "village_id": "3513010001",
      "photo_urls": [] // Kosongkan dulu, upload foto terpisah
    }
    ```

### 📸 Upload Report Photo
**POST** `/reports/{report_id}/upload-photo`
- **Form Data**:
    - `file`: Image file (JPG/PNG max 10MB)
- **Response**:
    ```json
    {
      "photo_url": "/uploads/reports/xyz.jpg",
      "upload_time": "..."
    }
    ```

### 📍 Find Evacuation Route
**GET** `/evacuation/routes`
- **Query Params**:
    - `from_lat`, `from_lng`: Current location
- **Response**:
    ```json
    {
      "total_distance_km": 2.5,
      "estimated_time_min": 30,
      "to_shelter": {
        "name": "Masjid Besar",
        "lat": -7.7200,
        "lng": 113.4600
      },
      "steps": [
        {
          "instruction": "Jalan terus 100m",
          "coordinates": { "lat": ..., "lng": ... }
        }
      ]
    }
    ```

---

## 3. Data Models

### Risk Levels
| Level | Color | Meaning |
|-------|-------|---------|
| 1-2 | Green | Low / Waspada |
| 3 | Yellow | Medium / Siaga |
| 4 | Orange | High / Awas |
| 5 | Red | Extreme / Bahaya |

### Report Status
- `pending`: Menunggu verifikasi (Default)
- `verified`: Terverifikasi oleh petugas/AI
- `rejected`: Laporan palsu/spam
- `resolved`: Penanganan selesai

---

## 4. Error Handling
- **401 Unauthorized**: Token expired/invalid. Lakukan Login ulang.
- **422 Validation Error**: Data input salah format (cek JSON body).
- **500 Internal Error**: Masalah server, hubungi backend team.
