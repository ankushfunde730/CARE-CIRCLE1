from contextlib import asynccontextmanager
import jwt
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import Base, SessionLocal, engine
from .routes import (
    agents,
    alerts,
    appointments,
    audit,
    auth,
    care_circle,
    checkins,
    demo,
    emergency,
    notifications,
    reports,
    research,
    tasks,
    voice,
)
from .seed import seed_demo_data
from .services.notification_service import ws_manager


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_data(db, force_reset=False)
    finally:
        db.close()
    yield


app = FastAPI(
    title="The Care Circle API",
    description="Agentic AI-Powered Elderly Care, Safety and Coordination Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (
    auth.router,
    care_circle.router,
    checkins.router,
    tasks.router,
    alerts.router,
    emergency.router,
    appointments.router,
    notifications.router,
    agents.router,
    reports.router,
    research.router,
    voice.router,
    audit.router,
    demo.router,
):
    app.include_router(router)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "database": "sqlite" if settings.DATABASE_URL.startswith("sqlite") else "external",
        "sms_provider": settings.SMS_PROVIDER,
        "llm_configured": bool(settings.OPENAI_API_KEY),
        "olostep_configured": bool(settings.OLOSTEP_API_KEY),
        "default_city": settings.DEFAULT_CITY,
    }


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = ""):
    user_id = None
    try:
        if not token:
            await websocket.close(code=1008)
            return
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id = int(payload["sub"])
    except Exception:
        await websocket.close(code=1008)
        return

    await ws_manager.connect(user_id, websocket)
    try:
        while True:
            _ = await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(user_id, websocket)
