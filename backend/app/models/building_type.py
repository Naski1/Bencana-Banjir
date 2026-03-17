from sqlalchemy import Column, String
from sqlalchemy.orm import relationship
import uuid

from app.core.database import Base

class BuildingType(Base):
    __tablename__ = "building_types"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(String, unique=True, index=True, nullable=False)
    description = Column(String, nullable=True)
    icon = Column(String, nullable=True) # Optional icon identifier

    # Add relationships later if needed (e.g. to Shelters or Reports)
    
    def __repr__(self):
        return f"<BuildingType {self.name}>"
