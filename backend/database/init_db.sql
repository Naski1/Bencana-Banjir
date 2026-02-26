-- ============================================================
-- Disaster Preparedness Database Initialization
-- PostgreSQL 16 + PostGIS 3.4
-- ============================================================

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "postgis";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";  -- For text search

-- ============================================================
-- USERS TABLE
-- ============================================================
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    phone VARCHAR(20) UNIQUE NOT NULL,
    email VARCHAR(255) UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(255),
    device_token TEXT,
    location GEOGRAPHY(POINT, 4326),
    emergency_contact JSONB DEFAULT '{}',
    is_active BOOLEAN DEFAULT TRUE,
    is_admin BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    last_location_update TIMESTAMP
);

CREATE INDEX idx_users_phone ON users(phone);
CREATE INDEX idx_users_email ON users(email);
CREATE INDEX idx_users_location ON users USING GIST(location);

-- ============================================================
-- DISASTER ZONES TABLE
-- ============================================================
CREATE TABLE IF NOT EXISTS disaster_zones (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    disaster_type VARCHAR(50) NOT NULL,
    risk_level INTEGER NOT NULL DEFAULT 1,
    geometry GEOGRAPHY(POLYGON, 4326) NOT NULL,
    center_point GEOGRAPHY(POINT, 4326),
    sensor_data JSONB DEFAULT '{}',
    ai_risk_score FLOAT,
    ai_last_updated TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW(),
    
    CONSTRAINT ck_disaster_zones_risk_level CHECK (risk_level >= 1 AND risk_level <= 5),
    CONSTRAINT ck_disaster_zones_disaster_type CHECK (
        disaster_type IN ('flood', 'earthquake', 'landslide', 'fire', 'tsunami', 'other')
    )
);

CREATE INDEX idx_zones_disaster_type ON disaster_zones(disaster_type);
CREATE INDEX idx_zones_geometry ON disaster_zones USING GIST(geometry);
CREATE INDEX idx_zones_center_point ON disaster_zones USING GIST(center_point);

-- ============================================================
-- ALERTS TABLE (CAP Compliant)
-- ============================================================
CREATE TABLE IF NOT EXISTS alerts (
    id SERIAL PRIMARY KEY,
    identifier VARCHAR(255) UNIQUE NOT NULL DEFAULT 'alert-' || substr(md5(random()::text), 1, 12),
    zone_id INTEGER REFERENCES disaster_zones(id) ON DELETE SET NULL,
    
    -- CAP Core Fields
    status VARCHAR(20) DEFAULT 'actual',
    msg_type VARCHAR(20) DEFAULT 'alert',
    scope VARCHAR(20) DEFAULT 'public',
    
    -- Alert Content
    severity VARCHAR(20) NOT NULL,
    urgency VARCHAR(20) DEFAULT 'immediate',
    certainty VARCHAR(20) DEFAULT 'observed',
    headline VARCHAR(500) NOT NULL,
    description TEXT NOT NULL,
    instruction TEXT,
    event_type VARCHAR(50) NOT NULL,
    
    -- AI Data
    ai_confidence FLOAT,
    ai_model_version VARCHAR(50),
    
    -- Metadata
    metadata JSONB DEFAULT '{}',
    affected_areas JSONB,
    source VARCHAR(100) DEFAULT 'system',
    
    -- Timestamps
    effective_at TIMESTAMP DEFAULT NOW(),
    expires_at TIMESTAMP,
    sent_at TIMESTAMP DEFAULT NOW(),
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_alerts_zone_id ON alerts(zone_id);
CREATE INDEX idx_alerts_severity ON alerts(severity);
CREATE INDEX idx_alerts_event_type ON alerts(event_type);
CREATE INDEX idx_alerts_sent_at ON alerts(sent_at DESC);
CREATE INDEX idx_alerts_status ON alerts(status);

-- ============================================================
-- REPORTS TABLE (Crowdsourced)
-- ============================================================
CREATE TABLE IF NOT EXISTS reports (
    id SERIAL PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type VARCHAR(50) NOT NULL,
    title VARCHAR(255) NOT NULL,
    description TEXT,
    location GEOGRAPHY(POINT, 4326) NOT NULL,
    address TEXT,
    photo_urls JSONB DEFAULT '[]',
    
    -- AI Analysis
    ai_damage_analysis JSONB,
    ai_analyzed BOOLEAN DEFAULT FALSE,
    ai_verified BOOLEAN DEFAULT FALSE,
    
    -- Status
    status VARCHAR(20) DEFAULT 'pending',
    verified_by UUID REFERENCES users(id) ON DELETE SET NULL,
    verification_notes TEXT,
    priority INTEGER DEFAULT 5,
    
    -- Related zone
    zone_id INTEGER REFERENCES disaster_zones(id) ON DELETE SET NULL,
    
    -- Response tracking
    response_status VARCHAR(50),
    responded_at TIMESTAMP,
    
    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_reports_user_id ON reports(user_id);
CREATE INDEX idx_reports_type ON reports(type);
CREATE INDEX idx_reports_status ON reports(status);
CREATE INDEX idx_reports_location ON reports USING GIST(location);
CREATE INDEX idx_reports_created_at ON reports(created_at DESC);

-- ============================================================
-- SHELTERS TABLE
-- ============================================================
CREATE TABLE IF NOT EXISTS shelters (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    address TEXT NOT NULL,
    location GEOGRAPHY(POINT, 4326) NOT NULL,
    type VARCHAR(50) NOT NULL,  -- school, mosque, community_center, stadium
    capacity INTEGER NOT NULL DEFAULT 0,
    current_occupancy INTEGER DEFAULT 0,
    facilities JSONB DEFAULT '[]',
    contact VARCHAR(100),
    is_open BOOLEAN DEFAULT TRUE,
    is_verified BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_shelters_location ON shelters USING GIST(location);
CREATE INDEX idx_shelters_type ON shelters(type);
CREATE INDEX idx_shelters_is_open ON shelters(is_open);

-- ============================================================
-- AUDIT LOG TABLE (For Compliance)
-- ============================================================
CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    user_id UUID REFERENCES users(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    resource_type VARCHAR(50) NOT NULL,
    resource_id VARCHAR(100),
    details JSONB,
    ip_address INET,
    user_agent TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_audit_logs_user_id ON audit_logs(user_id);
CREATE INDEX idx_audit_logs_action ON audit_logs(action);
CREATE INDEX idx_audit_logs_created_at ON audit_logs(created_at DESC);

-- ============================================================
-- SAMPLE DATA FOR DEVELOPMENT
-- ============================================================

-- Sample disaster zones
INSERT INTO disaster_zones (name, description, disaster_type, risk_level, geometry, sensor_data) VALUES
(
    'Zona Banjir Kampung Melayu',
    'Area rawan banjir di sekitar Kampung Melayu, Jakarta Timur',
    'flood',
    4,
    ST_GeogFromText('SRID=4326;POLYGON((106.8600 -6.2200, 106.8700 -6.2200, 106.8700 -6.2100, 106.8600 -6.2100, 106.8600 -6.2200))'),
    '{"water_level": 120, "rainfall": 45, "last_update": "2024-01-01T00:00:00Z"}'
),
(
    'Zona Banjir Bidara Cina',
    'Area langganan banjir di Bidara Cina',
    'flood',
    3,
    ST_GeogFromText('SRID=4326;POLYGON((106.8500 -6.2300, 106.8600 -6.2300, 106.8600 -6.2200, 106.8500 -6.2200, 106.8500 -6.2300))'),
    '{"water_level": 80, "rainfall": 30, "last_update": "2024-01-01T00:00:00Z"}'
),
(
    'Zona Longsor Puncak',
    'Area rawan longsor di kawasan Puncak Bogor',
    'landslide',
    4,
    ST_GeogFromText('SRID=4326;POLYGON((106.9500 -6.6500, 106.9600 -6.6500, 106.9600 -6.6400, 106.9500 -6.6400, 106.9500 -6.6500))'),
    '{"soil_moisture": 85, "rainfall": 60, "last_update": "2024-01-01T00:00:00Z"}'
);

-- Sample shelters
INSERT INTO shelters (name, address, location, type, capacity, current_occupancy, facilities, contact, is_open) VALUES
(
    'Gedung Balai Desa Cempaka',
    'Jl. Cempaka No. 15, Kec. Cempaka',
    ST_GeogFromText('SRID=4326;POINT(106.8456 -6.2088)'),
    'community_center',
    200,
    45,
    '["toilet", "dapur_umum", "p3k", "mushola"]',
    '021-12345678',
    true
),
(
    'Masjid Agung Al-Hidayah',
    'Jl. Masjid Raya No. 1',
    ST_GeogFromText('SRID=4326;POINT(106.8520 -6.2150)'),
    'mosque',
    500,
    120,
    '["toilet", "mushola", "p3k", "air_bersih"]',
    '021-87654321',
    true
),
(
    'SDN Melati 01',
    'Jl. Pendidikan No. 8',
    ST_GeogFromText('SRID=4326;POINT(106.8400 -6.2020)'),
    'school',
    300,
    80,
    '["toilet", "lapangan", "p3k", "dapur_umum"]',
    '021-11112222',
    true
),
(
    'GOR Kecamatan',
    'Jl. Olahraga No. 5',
    ST_GeogFromText('SRID=4326;POINT(106.8550 -6.1980)'),
    'stadium',
    1000,
    250,
    '["toilet", "p3k", "dapur_umum", "posko_kesehatan", "mushola"]',
    '021-33334444',
    true
);

-- Create function to auto-update updated_at
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Apply trigger to all tables
CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_zones_updated_at BEFORE UPDATE ON disaster_zones
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_alerts_updated_at BEFORE UPDATE ON alerts
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_reports_updated_at BEFORE UPDATE ON reports
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_shelters_updated_at BEFORE UPDATE ON shelters
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ============================================================
-- GRANT PERMISSIONS
-- ============================================================
-- (Add role-based permissions as needed in production)

COMMENT ON TABLE users IS 'User accounts with authentication and location';
COMMENT ON TABLE disaster_zones IS 'Geospatial disaster zones with risk levels';
COMMENT ON TABLE alerts IS 'CAP-compliant emergency alerts';
COMMENT ON TABLE reports IS 'Crowdsourced disaster reports from users';
COMMENT ON TABLE shelters IS 'Emergency evacuation shelters';
COMMENT ON TABLE audit_logs IS 'System audit logs for compliance';
