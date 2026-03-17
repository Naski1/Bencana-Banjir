from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.deps import require_role
from app.models.user import User
from app.models.building_type import BuildingType
from app.schemas.building_type import BuildingTypeCreate, BuildingTypeUpdate, BuildingTypeResponse

router = APIRouter(prefix="/building-types", tags=["🏢 Master Data - Tipe Bangunan"])

@router.get("/", response_model=List[BuildingTypeResponse])
async def list_building_types(db: AsyncSession = Depends(get_db)):
    """
    Get all building types. Publicly accessible for dropdowns etc.
    """
    result = await db.execute(select(BuildingType).order_by(BuildingType.name.asc()))
    return result.scalars().all()

@router.post("/", response_model=BuildingTypeResponse, status_code=201)
async def create_building_type(
    data: BuildingTypeCreate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(["admin"]))
):
    """
    Create a new building type (Admin Only).
    """
    # Check if duplicate name
    result = await db.execute(select(BuildingType).where(BuildingType.name == data.name))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Tipe bangunan dengan nama tersebut sudah ada")

    new_type = BuildingType(
        name=data.name,
        description=data.description,
        icon=data.icon
    )
    
    db.add(new_type)
    await db.commit()
    await db.refresh(new_type)
    return new_type

@router.put("/{type_id}", response_model=BuildingTypeResponse)
async def update_building_type(
    type_id: str,
    data: BuildingTypeUpdate,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(["admin"]))
):
    """
    Update a building type (Admin Only).
    """
    result = await db.execute(select(BuildingType).where(BuildingType.id == type_id))
    btype = result.scalar_one_or_none()
    
    if not btype:
        raise HTTPException(status_code=404, detail="Tipe bangunan tidak ditemukan")
        
    for key, value in data.dict(exclude_unset=True).items():
        setattr(btype, key, value)
        
    await db.commit()
    await db.refresh(btype)
    return btype

@router.delete("/{type_id}", status_code=204)
async def delete_building_type(
    type_id: str,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_role(["admin"]))
):
    """
    Delete a building type (Admin Only).
    """
    result = await db.execute(select(BuildingType).where(BuildingType.id == type_id))
    btype = result.scalar_one_or_none()
    
    if not btype:
        raise HTTPException(status_code=404, detail="Tipe bangunan tidak ditemukan")
        
    await db.delete(btype)
    await db.commit()
    return None
