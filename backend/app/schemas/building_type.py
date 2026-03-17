from pydantic import BaseModel, ConfigDict
from typing import Optional

class BuildingTypeBase(BaseModel):
    name: str
    description: Optional[str] = None
    icon: Optional[str] = None

class BuildingTypeCreate(BuildingTypeBase):
    pass

class BuildingTypeUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    icon: Optional[str] = None

class BuildingTypeResponse(BuildingTypeBase):
    id: str

    model_config = ConfigDict(from_attributes=True)
