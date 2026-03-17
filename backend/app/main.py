"""
Disaster Preparedness API - Main Application Entry Point

A comprehensive backend for AI-based disaster preparedness with:
- Real-time alerts and notifications
- Geospatial disaster zone management  
- Crowdsourced disaster reporting
- NLP-powered chatbot assistance
- Evacuation route optimization

Built with FastAPI, PostgreSQL/PostGIS, and AI integration.
Compliant with CAP (Common Alerting Protocol) standards.
"""
from contextlib import asynccontextmanager
from datetime import datetime
import os

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import settings
from app.core.database import init_db, close_db
from app.core.seed import seed_database
from app.routes import (
    auth_router,
    zones_router,
    alerts_router,
    reports_router,
    chatbot_router,
    evacuation_router,
    admin_router,
    proxy_router,
    earthquakes_router,
    weather_router,
    floods_router,
    petugas_router,
    ai_summaries_router,
    river_router
)
from app.routes.building_type import router as building_types_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifecycle manager"""
    # Startup
    print(f"Starting {settings.app_name} v{settings.app_version}")
    
    # Create upload directories
    os.makedirs(os.path.join(settings.upload_dir, "reports"), exist_ok=True)
    
    # Initialize database (create tables if needed)
    await init_db()
    await seed_database()
    
    print("Application started successfully")
    
    yield
    
    # Shutdown
    print("Shutting down application...")
    await close_db()
    print("Cleanup complete")


# Create FastAPI application
app = FastAPI(
    title=settings.app_name,
    description=__doc__,
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json"
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/v1/ping-test")
def ping_test():
    return {"status": "ok", "message": "Main is reloading!"}

# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Handle uncaught exceptions"""
    if settings.debug:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": str(exc),
                "type": type(exc).__name__
            }
        )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Terjadi kesalahan internal server"}
    )


# Static files for uploads
if os.path.exists(settings.upload_dir):
    app.mount("/uploads", StaticFiles(directory=settings.upload_dir), name="uploads")


# API Routes (all under /api/v1)
API_PREFIX = "/api/v1"

app.include_router(auth_router, prefix=API_PREFIX)
app.include_router(zones_router, prefix=API_PREFIX)
app.include_router(alerts_router, prefix=API_PREFIX)
app.include_router(reports_router, prefix=API_PREFIX)
app.include_router(chatbot_router, prefix=API_PREFIX)
app.include_router(evacuation_router, prefix=API_PREFIX)
app.include_router(admin_router, prefix=API_PREFIX)
app.include_router(proxy_router, prefix=API_PREFIX)
app.include_router(earthquakes_router, prefix=API_PREFIX)
app.include_router(weather_router, prefix=API_PREFIX)
app.include_router(floods_router, prefix=API_PREFIX)
app.include_router(petugas_router, prefix=API_PREFIX)
app.include_router(ai_summaries_router, prefix=API_PREFIX)
app.include_router(river_router, prefix=f"{API_PREFIX}/rivers", tags=["Rivers"])
app.include_router(building_types_router, prefix=API_PREFIX)

# Health check endpoint
@app.get("/health", tags=["System"])
async def health_check():
    """
    Health check endpoint for monitoring and load balancers.
    """
    return {
        "status": "healthy",
        "version": settings.app_version,
        "timestamp": datetime.utcnow().isoformat(),
        "service": settings.app_name
    }


# Root endpoint
@app.get("/", tags=["System"])
async def root():
    """
    API root - provides basic info and links to documentation.
    """
    return {
        "message": f"Welcome to {settings.app_name}",
        "version": settings.app_version,
        "docs": "/docs",
        "health": "/health",
        "api_base": API_PREFIX
    }


# API info endpoint
@app.get(f"{API_PREFIX}", tags=["System"])
async def api_info():
    """
    API v1 information and available endpoints.
    """
    return {
        "version": "1.0.0",
        "endpoints": {
            "auth": f"{API_PREFIX}/auth",
            "zones": f"{API_PREFIX}/zones",
            "alerts": f"{API_PREFIX}/alerts",
            "reports": f"{API_PREFIX}/reports",
            "chatbot": f"{API_PREFIX}/chatbot",
            "evacuation": f"{API_PREFIX}/evacuation"
        },
        "documentation": "/docs",
        "compliance": ["CAP", "ISO 223", "EDXL"]
    }


if __name__ == "__main__":
    import uvicorn
    
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
        log_level="info"
    )
