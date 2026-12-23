from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from backend.app.api.v1.auth import router as auth_router
from backend.app.api.v1.groups import router as groups_router
from backend.app.api.v1.members import router as members_router
from backend.app.api.v1.extractions import router as extractions_router
from backend.app.core.config import settings
from backend.app.db.session import AsyncSessionLocal

app = FastAPI(
    title="Group Manager API",
    description="API برای پنل مدیریت ربات گروه",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.mount("/static", StaticFiles(directory="backend/app/static"), name="static")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(groups_router, prefix="/api/v1")
app.include_router(members_router, prefix="/api/v1")
app.include_router(extractions_router, prefix="/api/v1")


@app.get("/")
async def root():
    return FileResponse("backend/app/static/index.html")


@app.get("/health")
async def health():
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok"}
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "degraded", "database": "unavailable"},
        )


@app.middleware("http")
async def disable_mobile_cache(request, call_next):
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers[
            "Cache-Control"
        ] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
    return response