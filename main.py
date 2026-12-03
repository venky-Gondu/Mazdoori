import os
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from app.routes import (
    JobApplicationStatusUpdation,
    JobMatchingLogic,
    Maintance,
    userauth,
)

load_dotenv()

app = FastAPI(
    title="Mazdoori API",
    description="API for Mazdoori Agricultural Labor Matching Platform",
    version="1.1.0",
)

raw_origins = os.getenv(
    "ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173",
)
allowed_origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip() and origin.strip() != "*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Admin-Token"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-XSS-Protection"] = "0"
    return response


@app.get("/health", tags=["Health"])
def health_check():
    return {"status": "ok"}


app.include_router(userauth.router)
app.include_router(Maintance.router)
app.include_router(JobMatchingLogic.router)
app.include_router(JobApplicationStatusUpdation.router)
