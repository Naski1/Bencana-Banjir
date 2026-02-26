from .auth import router as auth_router
from .zones import router as zones_router
from .alerts import router as alerts_router
from .reports import router as reports_router
# from .chatbot import router as chatbot_router # Existing chatbot router likely needs update too
from .evacuation import router as evacuation_router
from .admin import router as admin_router
from .proxy import router as proxy_router

# New Routers
from .earthquakes import router as earthquakes_router
from .weather import router as weather_router
from .floods import router as floods_router
from .petugas import router as petugas_router
from .ai_summaries import router as ai_summaries_router
from .chatbot import router as chatbot_router # Re-importing to include in list
from .river import router as river_router
