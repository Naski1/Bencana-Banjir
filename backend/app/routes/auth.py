"""
Authentication routes - Register, Login, Token management
"""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.security import (
    verify_password,
    get_password_hash,
    create_tokens,
    verify_refresh_token,
    get_current_user_id,
    TokenResponse
)
from app.models.user import User
from app.schemas.user import UserCreate, UserLogin, UserResponse
from app.services.region_service import RegionService


router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    user_data: UserCreate,
    db: AsyncSession = Depends(get_db)
):
    """
    Register a new user account with mandatory regional mapping.
    """
    # Check if phone already exists
    result = await db.execute(
        select(User).where(User.phone == user_data.phone)
    )
    if result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Nomor telepon sudah terdaftar"
        )
    
    # 1. Validate & Enrich Region
    prov_name, city_name, dist_name, vill_name = await RegionService.validate_region_hierarchy(
        user_data.province_id, user_data.regency_id, user_data.district_id, user_data.village_id
    )
    full_address = f"{vill_name}, {dist_name}, {city_name}, {prov_name}"

    # 2. Create new user (Role forced to 'user')
    new_user = User(
        phone=user_data.phone,
        email=user_data.email,
        password_hash=get_password_hash(user_data.password),
        full_name=user_data.full_name,
        role="user",
        province_id=user_data.province_id,
        regency_id=user_data.regency_id,
        district_id=user_data.district_id,
        village_id=user_data.village_id,
        province_name=prov_name,
        regency_name=city_name,
        district_name=dist_name,
        village_name=vill_name,
        full_address=full_address,
        device_token=user_data.device_token,
        emergency_contact=user_data.emergency_contact.model_dump() if user_data.emergency_contact else None
    )
    
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    
    return new_user


@router.post("/login", response_model=TokenResponse)
async def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: AsyncSession = Depends(get_db)
):
    """
    Login with phone number and password.
    Returns access and refresh tokens.
    """
    # Find user by phone
    result = await db.execute(
        select(User).where(User.phone == form_data.username)
    )
    user = result.scalar_one_or_none()
    
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Nomor telepon atau password salah",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akun tidak aktif"
        )
    
    # Create tokens
    return create_tokens(str(user.id))


@router.post("/refresh-token", response_model=TokenResponse)
async def refresh_token(
    refresh_token: str,
    db: AsyncSession = Depends(get_db)
):
    """
    Get new access token using refresh token.
    """
    user_id = verify_refresh_token(refresh_token)
    
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token tidak valid atau kadaluarsa"
        )
    
    # Verify user still exists and is active
    result = await db.execute(
        select(User).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User tidak ditemukan atau tidak aktif"
        )
    
    return create_tokens(str(user.id))


@router.get("/me", response_model=UserResponse)
async def get_current_user(
    user_id: str = Depends(get_current_user_id),
    db: AsyncSession = Depends(get_db)
):
    """
    Get current authenticated user profile.
    """
    result = await db.execute(
        select(User).where(User.id == user_id)
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User tidak ditemukan"
        )
    
    return user


@router.post("/logout")
async def logout(
    user_id: str = Depends(get_current_user_id)
):
    """
    Logout user (client should discard tokens).
    
    Note: In production, you might want to blacklist tokens in Redis.
    """
    return {"message": "Berhasil logout", "success": True}
