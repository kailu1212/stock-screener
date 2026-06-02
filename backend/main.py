import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.database import init_db
from backend.routers import stocks, screener, watchlist
from backend.routers import sync as sync_router
from backend.scheduler import start_scheduler, stop_scheduler

app = FastAPI(title="台股選股工具 API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(stocks.router)
app.include_router(screener.router)
app.include_router(watchlist.router)
app.include_router(sync_router.router)

@app.on_event("startup")
def startup_event():
    init_db()
    if os.getenv("TESTING") != "1":
        start_scheduler()

@app.on_event("shutdown")
def shutdown_event():
    if os.getenv("TESTING") != "1":
        stop_scheduler()

@app.get("/health")
def health():
    return {"status": "ok"}
