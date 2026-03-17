"""
Administrator Routes
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.core.database import get_db
from app.core.deps import require_role
from app.models.user import User
from app.models.report import Report
from app.core.security import get_password_hash
from app.schemas.user import UserResponse, UserUpdate, UserCreateAdmin, UserAdminUpdate
from app.services.region_service import RegionService

router = APIRouter(prefix="/admin", tags=["👑 Administrator"])

@router.post("/users", response_model=UserResponse, status_code=201)
async def create_user(
    user_data: UserCreateAdmin,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(["admin"]))
):
    """
    Create a new user/petugas/admin directly.
    """
    # Check if number exists
    result = await db.execute(select(User).where(User.phone == user_data.phone))
    if result.scalar_one_or_none():
        raise HTTPException(400, "Nomor telepon sudah terdaftar")

    # Validate Region
    prov_name, city_name, dist_name, vill_name = await RegionService.validate_region_hierarchy(
        user_data.province_id, user_data.regency_id, user_data.district_id, user_data.village_id
    )
    full_address = f"{vill_name}, {dist_name}, {city_name}, {prov_name}"

    new_user = User(
        phone=user_data.phone,
        email=user_data.email,
        password_hash=get_password_hash(user_data.password),
        full_name=user_data.full_name,
        role=user_data.role,
        province_id=user_data.province_id,
        regency_id=user_data.regency_id,
        district_id=user_data.district_id,
        village_id=user_data.village_id,
        province_name=prov_name,
        regency_name=city_name,
        district_name=dist_name,
        village_name=vill_name,
        full_address=full_address,
        is_active=True
    )
    
    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)
    return new_user

@router.get("/users", response_model=List[UserResponse])
async def list_users(
    province_id: Optional[str] = None,
    regency_id: Optional[str] = None,
    district_id: Optional[str] = None,
    village_id: Optional[str] = None,
    role: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(["admin"]))
):
    """
    List all users with regional and role filtering.
    """
    stmt = select(User)
    if province_id: stmt = stmt.where(User.province_id == province_id)
    if regency_id: stmt = stmt.where(User.regency_id == regency_id)
    if district_id: stmt = stmt.where(User.district_id == district_id)
    if village_id: stmt = stmt.where(User.village_id == village_id)
    if role: stmt = stmt.where(User.role == role)
    
    stmt = stmt.order_by(User.created_at.desc())
    result = await db.execute(stmt)
    return result.scalars().all()

@router.put("/users/{user_id}/promote", response_model=UserResponse)
async def promote_user(
    user_id: str,
    update_data: UserUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(["admin"]))
):
    """
    Promote a user and assign operation region.
    """
    stmt = select(User).where(User.id == user_id)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(404, "User tidak ditemukan")
        
    if update_data.role:
        user.role = update_data.role
    
    if update_data.assigned_zone_id:
        user.assigned_zone_id = update_data.assigned_zone_id
        
    # Update Region if all IDs provided
    if all([update_data.province_id, update_data.regency_id, update_data.district_id, update_data.village_id]):
        prov_name, city_name, dist_name, vill_name = await RegionService.validate_region_hierarchy(
            update_data.province_id, update_data.regency_id, update_data.district_id, update_data.village_id
        )
        user.province_id = update_data.province_id
        user.regency_id = update_data.regency_id
        user.district_id = update_data.district_id
        user.village_id = update_data.village_id
        user.province_name = prov_name
        user.regency_name = city_name
        user.district_name = dist_name
        user.village_name = vill_name
        user.full_address = f"{vill_name}, {dist_name}, {city_name}, {prov_name}"

    await db.commit()
    await db.refresh(user)
    return user

@router.put("/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: str,
    update_data: UserAdminUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(["admin"]))
):
    """
    Update any user details (Admin only).
    """
    stmt = select(User).where(User.id == user_id)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(404, "User tidak ditemukan")
        
    # Check if number exists for another user
    if update_data.phone and update_data.phone != user.phone:
        check_stmt = select(User).where(User.phone == update_data.phone)
        check_result = await db.execute(check_stmt)
        if check_result.scalar_one_or_none():
            raise HTTPException(400, "Nomor telepon sudah digunakan pengguna lain")
        user.phone = update_data.phone

    if update_data.email is not None:
        user.email = update_data.email
    if update_data.full_name is not None:
        user.full_name = update_data.full_name
    if update_data.role is not None:
        user.role = update_data.role
    if update_data.password is not None:
        user.password_hash = get_password_hash(update_data.password)
    if update_data.is_active is not None:
        user.is_active = update_data.is_active
    if update_data.assigned_zone_id is not None:
        user.assigned_zone_id = update_data.assigned_zone_id
    if update_data.assigned_shelter_id is not None:
        user.assigned_shelter_id = update_data.assigned_shelter_id
        
    # Update Region if all IDs provided
    if all([update_data.province_id, update_data.regency_id, update_data.district_id, update_data.village_id]):
        prov_name, city_name, dist_name, vill_name = await RegionService.validate_region_hierarchy(
            update_data.province_id, update_data.regency_id, update_data.district_id, update_data.village_id
        )
        user.province_id = update_data.province_id
        user.regency_id = update_data.regency_id
        user.district_id = update_data.district_id
        user.village_id = update_data.village_id
        user.province_name = prov_name
        user.regency_name = city_name
        user.district_name = dist_name
        user.village_name = vill_name
        user.full_address = f"{vill_name}, {dist_name}, {city_name}, {prov_name}"

    await db.commit()
    await db.refresh(user)
    return user

@router.delete("/users/{user_id}", status_code=204)
async def delete_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(["admin"]))
):
    """
    Delete a user (Admin only).
    """
    stmt = select(User).where(User.id == user_id)
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(404, "User tidak ditemukan")
        
    await db.delete(user)
    await db.commit()
    return None

@router.get("/petugas/coverage")
async def get_petugas_coverage(
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(["admin"]))
):
    """
    Get statistics of petugas coverage per region.
    """
    stmt = select(
        User.province_name,
        User.regency_name,
        User.district_name,
        User.village_name,
        func.count(User.id).label("total_petugas")
    ).where(User.role == "petugas").group_by(
        User.province_name, User.regency_name, User.district_name, User.village_name
    )
    
    result = await db.execute(stmt)
    rows = result.all()
    
    return [
        {
            "province_name": r.province_name,
            "regency_name": r.regency_name,
            "district_name": r.district_name,
            "village_name": r.village_name,
            "total_petugas": r.total_petugas
        }
        for r in rows
    ]


@router.put("/shelters/{shelter_id}/assign/{user_id}")
async def assign_petugas_to_shelter(
    shelter_id: int,
    user_id: str,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(["admin"]))
):
    """
    Assign a petugas to a shelter (Admin only).
    """
    from app.models.shelter import Shelter as ShelterModel

    # Validate shelter exists
    shelter_result = await db.execute(select(ShelterModel).where(ShelterModel.id == shelter_id))
    shelter = shelter_result.scalar_one_or_none()
    if not shelter:
        raise HTTPException(404, "Shelter tidak ditemukan")

    # Validate user exists and is petugas
    user_result = await db.execute(select(User).where(User.id == user_id))
    target_user = user_result.scalar_one_or_none()
    if not target_user:
        raise HTTPException(404, "User tidak ditemukan")
    if target_user.role not in ["petugas", "admin"]:
        raise HTTPException(400, "Hanya petugas/admin yang bisa ditugaskan ke shelter")

    target_user.assigned_shelter_id = shelter_id
    await db.commit()
    await db.refresh(target_user)

    return {
        "message": f"Petugas {target_user.full_name or target_user.phone} berhasil ditugaskan ke shelter '{shelter.name}'",
        "user_id": str(target_user.id),
        "shelter_id": shelter.id,
        "shelter_name": shelter.name
    }


@router.delete("/shelters/{shelter_id}/unassign/{user_id}")
async def unassign_petugas_from_shelter(
    shelter_id: int,
    user_id: str,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(["admin"]))
):
    """
    Unassign a petugas from a shelter (Admin only).
    """
    user_result = await db.execute(select(User).where(User.id == user_id))
    target_user = user_result.scalar_one_or_none()
    if not target_user:
        raise HTTPException(404, "User tidak ditemukan")

    if target_user.assigned_shelter_id != shelter_id:
        raise HTTPException(400, "Petugas ini tidak ditugaskan ke shelter tersebut")

    target_user.assigned_shelter_id = None
    await db.commit()

    return {"message": "Petugas berhasil dihapus dari penugasan shelter", "success": True}

