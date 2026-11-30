from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db.collections import ensure_indexes
from app.db.mongo import close_mongo_client, get_mongo_database
from app.routes.alerts import router as alerts_router
from app.routes.devices import router as devices_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
	try:
		if settings.device_repository == "mongo":
			ensure_indexes(get_mongo_database())
		yield
	finally:
		close_mongo_client()


app = FastAPI(title="Device API", lifespan=lifespan)
app.add_middleware(
	CORSMiddleware,
	allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
	allow_credentials=True,
	allow_methods=["*"],
	allow_headers=["*"],
)


@app.get("/health", tags=["health"])
def health() -> dict[str, str]:
	return {"status": "ok"}


app.include_router(devices_router, prefix="/api")
app.include_router(alerts_router, prefix="/api")
