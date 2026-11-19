import sys
import asyncio

# Windows consoles default to cp437/cp1252; a stray "→" or "—" in any print() would raise
# UnicodeEncodeError inside request handlers (smart_intake's broad except turned that into
# "I'm having trouble processing that"). Never let logging take a request down.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from fastapi.security import HTTPBearer
from core.ollama import check_ollama_connection
from core.qdrant import ensure_collection_exists
from core.minio import ensure_bucket_exists
from core.auth import hash_password
from core.sandbox import purge_idle_sandboxes, PURGE_INTERVAL_SECONDS
from database import SessionLocal
from models.user import User
from routers import auth, chat, reports, unfinished, uploads, dashboard, historical, users, notifications, transcribe, vision, sandbox

security = HTTPBearer()


def _seed_coder_account():
    """
    Seeds the fixed 'Code' / 'Code' coder account if it doesn't exist yet.
    This is the only baseline-editor account, and it can never be created
    through any UI flow — only by this startup seed.
    """
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.username == "Code").first()
        if existing:
            return
        coder = User(
            username="Code",
            hashed_password=hash_password("Code"),
            role="coder",
            job_title="Baseline Editor",
        )
        db.add(coder)
        db.commit()
        print("[startup] seeded coder account (Code/Code)")
    finally:
        db.close()


async def _idle_purge_loop():
    while True:
        await asyncio.sleep(PURGE_INTERVAL_SECONDS)
        try:
            await purge_idle_sandboxes()
        except Exception as e:
            print(f"[sandbox] purge loop error: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Starting up...")

    _seed_coder_account()

    # Check Ollama
    ollama_ok = await check_ollama_connection()
    if ollama_ok:
        print("Ollama connection OK")
    else:
        print("WARNING: Cannot reach Ollama. Make sure it is running.")

    # Check Qdrant
    try:
        ensure_collection_exists()
        print("Qdrant connection OK")
    except Exception as e:
        print(f"WARNING: Cannot reach Qdrant: {e}")

    # Check MinIO
    try:
        ensure_bucket_exists()
        print("MinIO connection OK")
    except Exception as e:
        print(f"WARNING: Cannot reach MinIO: {e}")

    purge_task = asyncio.create_task(_idle_purge_loop())

    yield

    purge_task.cancel()
    print("Shutting down...")

app = FastAPI(title="Safety Chatbot API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/auth", tags=["auth"])
app.include_router(chat.router, prefix="/chat", tags=["chat"])
app.include_router(reports.router, prefix="/reports", tags=["reports"])
app.include_router(unfinished.router, prefix="/unfinished", tags=["unfinished"])
app.include_router(uploads.router, prefix="/uploads", tags=["uploads"])
app.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
app.include_router(historical.router, prefix="/historical", tags=["historical"])
app.include_router(users.router, prefix="/users", tags=["users"])
app.include_router(notifications.router, prefix="/notifications", tags=["notifications"])
app.include_router(transcribe.router, prefix="/transcribe", tags=["transcribe"])
app.include_router(vision.router, prefix="/vision", tags=["vision"])
app.include_router(sandbox.router, prefix="/sandbox", tags=["sandbox"])

@app.get("/")
async def root():
    return {"message": "Safety Chatbot API is running"}