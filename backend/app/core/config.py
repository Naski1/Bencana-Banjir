"""
Application configuration using Pydantic Settings
"""
from functools import lru_cache
from typing import List, Optional
from pydantic_settings import BaseSettings
from pydantic import Field, field_validator
import json


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""
    
    # Application
    app_name: str = Field(default="Disaster Preparedness API")
    app_version: str = Field(default="1.0.0")
    debug: bool = Field(default=False)
    secret_key: str = Field(default="change-me-in-production")
    
    # Database
    database_url: str = Field(
        default="sqlite+aiosqlite:///./disaster.db"
    )
    database_sync_url: str = Field(
        default="sqlite:///./disaster.db"
    )
    
    # Redis
    redis_url: str = Field(default="redis://localhost:6379/0")
    
    # JWT Authentication
    jwt_secret_key: str = Field(default="jwt-secret-change-me")
    jwt_algorithm: str = Field(default="HS256")
    access_token_expire_minutes: int = Field(default=30)
    refresh_token_expire_days: int = Field(default=7)
    
    # Firebase
    firebase_credentials_path: Optional[str] = Field(default=None)
    
    # External APIs
    bmkg_api_url: str = Field(default="https://data.bmkg.go.id")
    petabencana_api_url: str = Field(default="https://data.petabencana.id")
    regional_api_url: str = Field(default="https://www.emsifa.com/api-wilayah-indonesia/api")
    gemini_api_key: Optional[str] = Field(default=None)
    
    # AI Models
    flood_model_path: str = Field(default="./ai-models/flood_prediction.onnx")
    damage_model_path: str = Field(default="./ai-models/damage_analysis.onnx")
    
    # Storage
    upload_dir: str = Field(default="./uploads")
    max_upload_size: int = Field(default=10485760)  # 10MB
    
    # CORS
    cors_origins: List[str] = Field(
        default=["http://localhost:3000", "http://localhost:8080", "http://localhost:5173", "http://localhost:5174"]
    )
    
    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            return json.loads(v)
        return v
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance"""
    return Settings()


settings = get_settings()
