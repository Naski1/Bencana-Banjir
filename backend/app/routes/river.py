from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.database import get_db
from app.models.river import River, RiverStatus
from app.schemas.river import RiverCreate, RiverUpdate, RiverResponse

router = APIRouter()

@router.get("/", response_model=List[RiverResponse])
async def get_rivers(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(River))
    return result.scalars().all()

@router.post("/", response_model=RiverResponse)
async def create_river(river: RiverCreate, db: AsyncSession = Depends(get_db)):
    db_river = River(**river.dict())
    db.add(db_river)
    await db.commit()
    await db.refresh(db_river)
    return db_river

@router.put("/{river_id}", response_model=RiverResponse)
async def update_river(river_id: int, river_update: RiverUpdate, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(River).where(River.id == river_id))
    db_river = result.scalar_one_or_none()
    
    if not db_river:
        raise HTTPException(status_code=404, detail="River not found")
    
    update_data = river_update.dict(exclude_unset=True)
    
    # Auto-update status based on level if provided
    if 'current_level' in update_data and db_river.thresholds:
        level = update_data['current_level']
        thresholds = db_river.thresholds
        
        new_status = RiverStatus.NORMAL
        if level >= thresholds.get('awas', 9999):
            new_status = RiverStatus.AWAS
        elif level >= thresholds.get('siaga', 9999):
            new_status = RiverStatus.SIAGA
        elif level >= thresholds.get('waspada', 9999):
            new_status = RiverStatus.WASPADA
            
        # Only auto-update if status wasn't explicitly set in the request
        if 'status' not in update_data:
            update_data['status'] = new_status

    for key, value in update_data.items():
        setattr(db_river, key, value)
    
    await db.commit()
    await db.refresh(db_river)
    return db_river

@router.delete("/{river_id}")
async def delete_river(river_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(River).where(River.id == river_id))
    db_river = result.scalar_one_or_none()
    
    if not db_river:
        raise HTTPException(status_code=404, detail="River not found")
    
    await db.delete(db_river)
    await db.commit()
    return {"message": "River deleted"}
