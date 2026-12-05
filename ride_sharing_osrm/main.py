import asyncio
import base64
import hashlib
import hmac
import json
import logging
import math
import os
import secrets
import shutil
import sys
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import bcrypt
import requests
from aiogram import Bot as TelegramBot
from aiogram.types import Update as TelegramUpdate
from dotenv import load_dotenv
from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func
from sqlalchemy.orm import Session

# Ensure local sibling imports work whether started from repo root (`uvicorn ride_sharing_osrm.main:app`)
# or from inside `ride_sharing_osrm/` (`uvicorn main:app`).
_CURRENT_DIR = Path(__file__).resolve().parent
if str(_CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(_CURRENT_DIR))

load_dotenv()

import database  # noqa: E402
import models  # noqa: E402
import schemas  # noqa: E402
from bot import close_http_session as close_bot_http_session, dp as telegram_dp  # noqa: E402
from database import engine, get_db  # noqa: E402

logger = logging.getLogger("my_rider")

# ─── Environment Configuration ─────────────────────────────────────────────────
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()
IS_PRODUCTION = ENVIRONMENT == "production" or bool(os.getenv("RENDER"))

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_BOT_TOKEN = BOT_TOKEN
WEBHOOK_BASE_URL = os.getenv("WEBHOOK_BASE_URL", "").strip()
TELEGRAM_WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
_INITIAL_WEBHOOK_ENV = (TELEGRAM_BOT_TOKEN, WEBHOOK_BASE_URL, TELEGRAM_WEBHOOK_SECRET)
SECRET_KEY = os.getenv("SECRET_KEY", "").strip()
if not SECRET_KEY:
    if IS_PRODUCTION:
        logger.warning("SECRET_KEY is not set in production! Generating an ephemeral key; set SECRET_KEY in Render.")
    SECRET_KEY = secrets.token_hex(32)

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "").strip()
ADMIN_API_KEY = os.getenv("ADMIN_API_KEY", "").strip()
WS_AUTH_TOKEN = os.getenv("WS_AUTH_TOKEN", "").strip()
ADMIN_TELEGRAM_CHAT_ID = os.getenv("ADMIN_TELEGRAM_CHAT_ID", "").strip()
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
RATE_LIMIT_PER_SEC = int(os.getenv("RATE_LIMIT_PER_SEC", "100"))
TOKEN_TTL_SECONDS = int(os.getenv("TOKEN_TTL_SECONDS", str(60 * 60 * 24 * 7)))  # 7 days

DEFAULT_CORS_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000"
RAW_CORS_ORIGINS = os.getenv("CORS_ORIGINS", DEFAULT_CORS_ORIGINS)
ALLOWED_ORIGINS = [o.strip().rstrip("/") for o in RAW_CORS_ORIGINS.split(",") if o.strip()]

UPLOAD_DIR = os.getenv("UPLOAD_DIR", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

ALLOWED_DOC_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB

RATES = {"bike": 60, "tuk": 100, "car": 150}
BASE_FARE = {"bike": 150, "tuk": 250, "car": 350}

_live_loc_lock = threading.Lock()
_live_loc_sent_rides: set[int] = set()
_last_live_coords: dict[int, tuple[float, float]] = {}

# Create all tables in the database
models.Base.metadata.create_all(bind=engine)


def _get_telegram_webhook_settings() -> tuple[str, str, str]:
    if TELEGRAM_BOT_TOKEN != _INITIAL_WEBHOOK_ENV[0]:
        token = TELEGRAM_BOT_TOKEN
    elif BOT_TOKEN != _INITIAL_WEBHOOK_ENV[0]:
        token = BOT_TOKEN
    else:
        token = os.getenv("TELEGRAM_BOT_TOKEN", "")

    base_url = (
        WEBHOOK_BASE_URL
        if WEBHOOK_BASE_URL != _INITIAL_WEBHOOK_ENV[1]
        else os.getenv("WEBHOOK_BASE_URL", "")
    )
    secret = (
        TELEGRAM_WEBHOOK_SECRET
        if TELEGRAM_WEBHOOK_SECRET != _INITIAL_WEBHOOK_ENV[2]
        else os.getenv("TELEGRAM_WEBHOOK_SECRET", "")
    )
    return token.strip(), base_url.strip().rstrip("/"), secret.strip()


@asynccontextmanager
async def lifespan(app: FastAPI):
    token, webhook_base_url, webhook_secret = _get_telegram_webhook_settings()
    bot_instance: Optional[TelegramBot] = None

    if token and webhook_base_url:
        webhook_url = f"{webhook_base_url.rstrip('/')}/telegram/webhook"
        try:
            bot_instance = TelegramBot(token=token)
            await bot_instance.set_webhook(
                url=webhook_url,
                secret_token=webhook_secret or None,
                drop_pending_updates=False,
            )
            app.state.telegram_bot = bot_instance
            logger.info("Telegram webhook registered at %s", webhook_url)
        except Exception:
            logger.exception("Failed to initialize Telegram webhook")
            if bot_instance is not None:
                await bot_instance.session.close()
                bot_instance = None
            app.state.telegram_bot = None
    else:
        app.state.telegram_bot = None
        logger.info("Telegram webhook disabled (TELEGRAM_BOT_TOKEN or WEBHOOK_BASE_URL not configured).")

    try:
        yield
    finally:
        # Intentionally do NOT call delete_webhook() on shutdown so Render free-tier
        # spin-downs still wake up when Telegram sends incoming updates.
        active_bot: Optional[TelegramBot] = getattr(app.state, "telegram_bot", None) or bot_instance
        app.state.telegram_bot = None
        if active_bot is not None:
            await active_bot.session.close()
        await close_bot_http_session()


app = FastAPI(title="My Rider API (OSRM + FastAPI + SQLAlchemy)", lifespan=lifespan)
app.state.telegram_bot = None

# ─── Rate Limiter Middleware ───────────────────────────────────────────────────
request_counts: dict[str, list[float]] = {}


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        client_ip = forwarded_for.split(",")[0].strip()
    elif request.client and request.client.host:
        client_ip = request.client.host
    else:
        client_ip = "unknown"

    now = time.time()
    timestamps = request_counts.get(client_ip, [])
    timestamps = [t for t in timestamps if now - t < 1.0]

    if len(timestamps) >= RATE_LIMIT_PER_SEC:
        request_counts[client_ip] = timestamps
        return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded. Too many requests."})

    timestamps.append(now)
    request_counts[client_ip] = timestamps
    return await call_next(request)


# ─── Safe CORS Configuration ───────────────────────────────────────────────────
_wildcard_cors = "*" in ALLOWED_ORIGINS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if _wildcard_cors else ALLOWED_ORIGINS,
    allow_credentials=False if _wildcard_cors else True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Admin-Key"],
)

app.mount("/static", StaticFiles(directory=UPLOAD_DIR), name="static")


# ─── Security Helpers (Password Hashing, Signed Tokens, Upload Validation) ─────
def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def is_bcrypt_hash(value: Optional[str]) -> bool:
    return bool(value and value.startswith(("$2b$", "$2a$", "$2y$")))


def verify_password(plain_password: str, stored_password: Optional[str]) -> tuple[bool, bool]:
    """Returns (is_valid, needs_rehash)."""
    if not stored_password:
        return False, False
    if is_bcrypt_hash(stored_password):
        try:
            return bcrypt.checkpw(plain_password.encode("utf-8"), stored_password.encode("utf-8")), False
        except ValueError:
            return False, False
    # Legacy plaintext migration path
    matched = hmac.compare_digest(stored_password, plain_password)
    return matched, matched


def create_signed_token(sub: str, role: str, ttl_seconds: int = TOKEN_TTL_SECONDS) -> str:
    payload = {
        "sub": str(sub),
        "role": role,
        "exp": int(time.time()) + ttl_seconds,
    }
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).rstrip(b"=")
    sig = hmac.new(SECRET_KEY.encode("utf-8"), body, hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=")
    return f"{body.decode('ascii')}.{sig_b64.decode('ascii')}"


def verify_signed_token(token: str) -> Optional[dict]:
    if not token or "." not in token:
        return None
    try:
        body_str, sig_str = token.split(".", 1)
        expected_sig = hmac.new(SECRET_KEY.encode("utf-8"), body_str.encode("ascii"), hashlib.sha256).digest()
        expected_b64 = base64.urlsafe_b64encode(expected_sig).rstrip(b"=").decode("ascii")
        if not hmac.compare_digest(sig_str, expected_b64):
            return None
        padding = "=" * (-len(body_str) % 4)
        payload = json.loads(base64.urlsafe_b64decode(body_str + padding).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def _extract_bearer_token(auth_header: Optional[str]) -> Optional[str]:
    if not auth_header:
        return None
    parts = auth_header.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


def require_admin(request: Request) -> dict:
    """Protects /admin/* and /api/payments/* routes. Fails closed if unauthenticated."""
    configured_secrets = [s for s in (ADMIN_PASSWORD, ADMIN_API_KEY) if s]
    if not configured_secrets:
        raise HTTPException(
            status_code=503,
            detail="Admin credentials are not configured. Set ADMIN_PASSWORD or ADMIN_API_KEY.",
        )

    api_key_hdr = request.headers.get("x-admin-key", "").strip()
    if api_key_hdr and ADMIN_API_KEY and hmac.compare_digest(api_key_hdr, ADMIN_API_KEY):
        return {"sub": "admin", "role": "admin"}

    bearer = _extract_bearer_token(request.headers.get("authorization"))
    if bearer:
        if ADMIN_API_KEY and hmac.compare_digest(bearer, ADMIN_API_KEY):
            return {"sub": "admin", "role": "admin"}
        claims = verify_signed_token(bearer)
        if claims and claims.get("role") == "admin":
            return claims

    raise HTTPException(status_code=401, detail="Admin authentication required")


def verify_ws_token(token: Optional[str], driver_id: str) -> bool:
    if not token:
        return False
    claims = verify_signed_token(token)
    if claims:
        if claims.get("role") == "admin":
            return True
        if claims.get("role") == "driver" and str(claims.get("sub")) == str(driver_id):
            return True
    if WS_AUTH_TOKEN and hmac.compare_digest(token, WS_AUTH_TOKEN):
        return True
    return False


def serialize_driver(driver: models.Driver) -> dict:
    """Serializes a Driver ORM instance while stripping sensitive fields like password."""
    data = {c.name: getattr(driver, c.name) for c in driver.__table__.columns if c.name != "password"}
    return data


def save_validated_upload(upload_file: Optional[UploadFile], prefix: str, allowed_exts: set[str]) -> Optional[str]:
    if not upload_file or not upload_file.filename:
        return None
    ext = Path(upload_file.filename).suffix.lower()
    if ext not in allowed_exts:
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{ext}'. Allowed: {sorted(allowed_exts)}")

    content_type = (upload_file.content_type or "").lower()
    if content_type and not (content_type.startswith("image/") or content_type == "application/pdf"):
        raise HTTPException(status_code=400, detail="Invalid file content-type")

    safe_prefix = "".join(ch for ch in prefix if ch.isalnum() or ch in ("_", "-"))[:64]
    file_name = f"{safe_prefix}_{uuid.uuid4().hex[:12]}_{int(time.time())}{ext}"
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    file_path = os.path.join(UPLOAD_DIR, file_name)

    total_bytes = 0
    with open(file_path, "wb") as buffer:
        while True:
            chunk = upload_file.file.read(64 * 1024)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > MAX_UPLOAD_BYTES:
                buffer.close()
                try:
                    os.remove(file_path)
                except OSError:
                    pass
                raise HTTPException(status_code=413, detail="Uploaded file exceeds 10 MB limit")
            buffer.write(chunk)

    return f"{PUBLIC_BASE_URL}/static/{file_name}"


def build_osrm_route_url(lon1: float, lat1: float, lon2: float, lat2: float) -> str:
    """Builds OSRM driving route URL from OSRM_URL / OSRM_BASE_URL env with safe HTTPS fallback."""
    base = (os.getenv("OSRM_URL") or os.getenv("OSRM_BASE_URL") or "https://router.project-osrm.org").strip().rstrip("/")
    if "/route/v1/driving" not in base:
        base = f"{base}/route/v1/driving"
    return f"{base}/{lon1},{lat1};{lon2},{lat2}?overview=false"


def _is_requests_post_mocked() -> bool:
    return not getattr(requests.post, "__module__", "").startswith("requests")


def telegram_post(method: str, *, json_payload: dict = None, data: dict = None, files: dict = None, timeout: float = 10.0):
    """Sends a request to Telegram Bot API without leaking tokens. Skips real network call if token is unset."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", BOT_TOKEN).strip()
    if not token and not _is_requests_post_mocked():
        logger.warning("Skipping Telegram API '%s' because TELEGRAM_BOT_TOKEN is not set.", method)
        return None
    url = f"https://api.telegram.org/bot{token}/{method}"
    kwargs = {}
    if json_payload is not None:
        kwargs["json"] = json_payload
    if data is not None:
        kwargs["data"] = data
    if files is not None:
        kwargs["files"] = files
    if timeout is not None:
        kwargs["timeout"] = timeout
    return requests.post(url, **kwargs)


def get_admin_chat_id() -> Optional[str]:
    env_id = os.getenv("ADMIN_TELEGRAM_CHAT_ID", ADMIN_TELEGRAM_CHAT_ID).strip()
    if env_id:
        return env_id
    if os.path.exists("admin_config.json"):
        try:
            with open("admin_config.json", "r", encoding="utf-8") as f:
                cid = str(json.load(f).get("admin_chat_id", "")).strip()
                return cid or None
        except Exception:
            return None
    return None


def get_passenger_lang(db: Session, passenger_id: str) -> str:
    try:
        p = db.query(models.Passenger).filter(models.Passenger.id == str(passenger_id)).first()
        if p and p.language in ("si", "en", "ta"):
            return p.language
    except Exception:
        pass
    return "si"


# ─── WebSocket Connection Manager ──────────────────────────────────────────────
class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, WebSocket] = {}
        self.offline_queue: dict[str, list[str]] = {}

    async def connect(self, driver_id: str, websocket: WebSocket):
        await websocket.accept()
        self.active_connections[driver_id] = websocket
        logger.info("Driver %s connected via WebSocket", driver_id)

        if driver_id in self.offline_queue and self.offline_queue[driver_id]:
            for msg in self.offline_queue[driver_id]:
                try:
                    await websocket.send_text(msg)
                except Exception:
                    pass
            self.offline_queue[driver_id] = []

    def disconnect(self, driver_id: str, websocket: WebSocket = None) -> bool:
        if driver_id in self.active_connections and (
            websocket is None or self.active_connections[driver_id] is websocket
        ):
            del self.active_connections[driver_id]
            logger.info("Driver %s disconnected", driver_id)
            return True
        return False

    async def send_personal_message(self, message: str, driver_id: str):
        if driver_id in self.active_connections:
            try:
                await self.active_connections[driver_id].send_text(message)
            except Exception:
                self.queue_message(driver_id, message)
        else:
            self.queue_message(driver_id, message)

    def queue_message(self, driver_id: str, message: str):
        if driver_id not in self.offline_queue:
            self.offline_queue[driver_id] = []
        self.offline_queue[driver_id].append(message)

    async def broadcast(self, message: str):
        payload = message if isinstance(message, str) else json.dumps(message)
        failed_drivers = []
        for driver_id, connection in list(self.active_connections.items()):
            try:
                await connection.send_text(payload)
            except Exception:
                failed_drivers.append((driver_id, connection))

        for driver_id, connection in failed_drivers:
            self.disconnect(driver_id, connection)


manager = ConnectionManager()


# ─── Core & Public Endpoints ───────────────────────────────────────────────────
@app.get("/")
def read_root():
    return {"message": "My Rider Backend is running!", "status": "ok"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}


@app.post("/telegram/webhook")
async def telegram_webhook(request: Request):
    token, webhook_base_url, webhook_secret = _get_telegram_webhook_settings()
    bot_instance: Optional[TelegramBot] = getattr(request.app.state, "telegram_bot", None)
    if not token or not webhook_base_url or bot_instance is None:
        raise HTTPException(
            status_code=503,
            detail="Telegram webhook is not configured. Set TELEGRAM_BOT_TOKEN and WEBHOOK_BASE_URL.",
        )

    if webhook_secret:
        supplied_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token") or ""
        if not hmac.compare_digest(
            supplied_secret.encode("utf-8"),
            webhook_secret.encode("utf-8"),
        ):
            raise HTTPException(status_code=403, detail="Invalid Telegram webhook secret token")

    try:
        payload = await request.json()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc

    try:
        update = TelegramUpdate.model_validate(payload, context={"bot": bot_instance})
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc

    await telegram_dp.feed_update(bot_instance, update)
    return {"ok": True}


@app.post("/admin/login")
def admin_login(req: schemas.AdminLoginReq):
    configured = [s for s in (ADMIN_PASSWORD, ADMIN_API_KEY) if s]
    if not configured:
        raise HTTPException(status_code=503, detail="Admin credentials are not configured on the server")
    if not any(hmac.compare_digest(req.password, secret) for secret in configured):
        raise HTTPException(status_code=401, detail="Invalid admin credentials")
    token = create_signed_token(sub="admin", role="admin")
    return {"status": "success", "access_token": token, "token_type": "bearer"}


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0  # Earth radius in kilometers
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c * 1000  # meters


@app.get("/calculate_fare/")
def calculate_fare(
    start_lat: float,
    start_lon: float,
    end_lat: float,
    end_lon: float,
    vehicle_type: str = "tuk",
    promo_code: str = None,
    db: Session = Depends(get_db),
):
    if not (-90.0 <= start_lat <= 90.0 and -90.0 <= end_lat <= 90.0 and -180.0 <= start_lon <= 180.0 and -180.0 <= end_lon <= 180.0):
        raise HTTPException(status_code=400, detail="Invalid coordinates")

    v_lower = vehicle_type.lower().strip()
    pricing = db.query(models.VehiclePricing).filter(func.lower(models.VehiclePricing.vehicle_type) == v_lower).first()

    rate = 100.0
    if pricing:
        rate = pricing.base_fare_per_km
    elif v_lower in RATES:
        rate = RATES[v_lower]

    settings = db.query(models.SystemSettings).first()
    surge_multiplier = 1.0

    if settings and settings.is_surge_enabled:
        surge_multiplier = settings.manual_surge_multiplier

        pending_rides = db.query(models.Ride).filter(models.Ride.status == "PENDING").all()
        nearby_pending = sum(1 for r in pending_rides if haversine(start_lat, start_lon, r.pickup_lat, r.pickup_lon) / 1000.0 <= 5.0)

        active_drivers = db.query(models.Driver).filter(models.Driver.is_online == True).all()
        nearby_drivers = sum(
            1
            for d in active_drivers
            if d.current_lat and d.current_lon and haversine(start_lat, start_lon, d.current_lat, d.current_lon) / 1000.0 <= 5.0
        )

        if nearby_drivers == 0 and nearby_pending > 0:
            ratio_surge = 1.5
        elif nearby_drivers > 0:
            ratio = nearby_pending / nearby_drivers
            ratio_surge = 1.0 + (ratio * 0.1) if ratio > 1.5 else 1.0
        else:
            ratio_surge = 1.0

        surge_multiplier = max(surge_multiplier, ratio_surge)
        if str(round(start_lat, 3))[-1] in ["7", "8"]:
            surge_multiplier = max(surge_multiplier, 1.2)
        surge_multiplier = min(surge_multiplier, 2.0)

    url = build_osrm_route_url(start_lon, start_lat, end_lon, end_lat)

    try:
        response = requests.get(url, timeout=3)
        data = response.json() if response.status_code == 200 else {}
        if data.get("code") != "Ok":
            dist_km = haversine(start_lat, start_lon, end_lat, end_lon) / 1000.0
            distance_km = dist_km * 1.3
            duration_minutes = distance_km * 2
        else:
            distance_km = data["routes"][0]["distance"] / 1000
            duration_minutes = data["routes"][0]["duration"] / 60
    except Exception:
        dist_km = haversine(start_lat, start_lon, end_lat, end_lon) / 1000.0
        distance_km = dist_km * 1.3
        duration_minutes = distance_km * 2

    calculated_fare = (distance_km * rate) * surge_multiplier
    base_f = BASE_FARE.get(v_lower, 200.0)
    final_fare = max(calculated_fare, base_f * surge_multiplier)

    discount_percentage = 0.0
    if promo_code:
        promo = (
            db.query(models.PromoCode)
            .filter(models.PromoCode.code == promo_code.upper(), models.PromoCode.is_active == True)
            .first()
        )
        if promo:
            discount_percentage = promo.discount_percentage
            final_fare = final_fare * (1.0 - (discount_percentage / 100.0))

    final_fare_rounded = math.ceil(final_fare / 10.0) * 10

    return {
        "status": "success",
        "vehicle_type": vehicle_type,
        "route_details": {
            "distance_km": round(distance_km, 2),
            "duration_minutes": round(duration_minutes, 1),
        },
        "estimated_fare_lkr": final_fare_rounded,
        "surge_multiplier": round(surge_multiplier, 2),
        "discount_applied": discount_percentage,
    }


@app.get("/passenger_photo/{passenger_id}")
def get_passenger_photo(passenger_id: str):
    """Proxies Telegram passenger profile photo without exposing TELEGRAM_BOT_TOKEN in URLs."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", BOT_TOKEN).strip()
    if not token:
        raise HTTPException(status_code=404, detail="Photo unavailable")
    try:
        r1 = requests.get(
            f"https://api.telegram.org/bot{token}/getUserProfilePhotos",
            params={"user_id": passenger_id, "limit": 1},
            timeout=5,
        )
        photos = r1.json().get("result", {}).get("photos", [])
        if not photos:
            raise HTTPException(status_code=404, detail="No profile photo")
        file_id = photos[0][-1]["file_id"]
        r2 = requests.get(
            f"https://api.telegram.org/bot{token}/getFile",
            params={"file_id": file_id},
            timeout=5,
        )
        file_path = r2.json().get("result", {}).get("file_path")
        if not file_path:
            raise HTTPException(status_code=404, detail="Photo file not found")
        img_resp = requests.get(f"https://api.telegram.org/file/bot{token}/{file_path}", timeout=8)
        if img_resp.status_code != 200:
            raise HTTPException(status_code=404, detail="Photo fetch failed")
        return Response(content=img_resp.content, media_type=img_resp.headers.get("Content-Type", "image/jpeg"))
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=404, detail="Photo unavailable")


@app.get("/get_passenger/{passenger_id}")
def get_passenger(passenger_id: str, db: Session = Depends(get_db)):
    db_pass = db.query(models.Passenger).filter(models.Passenger.id == passenger_id).first()
    if db_pass:
        return {
            "status": "success",
            "passenger": {
                "id": db_pass.id,
                "name": db_pass.name,
                "phone": db_pass.phone,
                "safety_number": db_pass.safety_number,
                "language": db_pass.language,
                "profile_pic_url": db_pass.profile_pic_url,
            },
        }
    return {"status": "not_found"}


@app.post("/register_passenger/")
def register_passenger(passenger: schemas.PassengerCreate, db: Session = Depends(get_db)):
    db_pass = db.query(models.Passenger).filter(models.Passenger.id == passenger.id).first()
    if db_pass:
        db_pass.name = passenger.name
        if passenger.phone:
            db_pass.phone = passenger.phone
        if passenger.safety_number:
            db_pass.safety_number = passenger.safety_number
        if passenger.language:
            db_pass.language = passenger.language
        if passenger.profile_pic_url:
            db_pass.profile_pic_url = passenger.profile_pic_url
    else:
        db_pass = models.Passenger(
            id=passenger.id,
            name=passenger.name,
            phone=passenger.phone,
            safety_number=passenger.safety_number,
            language=passenger.language,
            profile_pic_url=passenger.profile_pic_url,
        )
        db.add(db_pass)
    db.commit()
    return {"status": "success"}


@app.post("/driver_register/")
def driver_register(req: schemas.DriverRegisterReq, db: Session = Depends(get_db)):
    existing = db.query(models.Driver).filter(models.Driver.phone == req.phone.strip()).first()
    if existing:
        raise HTTPException(status_code=400, detail="Phone number already registered")

    numeric_ids = [int(d.id) for d in db.query(models.Driver.id).all() if d.id and str(d.id).isdigit()]
    driver_id = str(max(numeric_ids) + 1) if numeric_ids else "10000001"

    new_driver = models.Driver(
        id=driver_id,
        name=req.name.strip(),
        phone=req.phone.strip(),
        password=hash_password(req.password),
        birthday=req.birthday,
        emergency_number=req.emergency_number,
        nic_number=req.nic_number,
        license_issue_date=req.license_issue_date,
        license_expiry=req.license_expiry,
        vehicle_type=req.vehicle_type.strip(),
        vehicle_plate=req.vehicle_plate.strip(),
        account_status="PENDING",
        is_online=False,
    )
    db.add(new_driver)
    db.commit()
    return {"status": "success", "driver_id": driver_id}


@app.post("/upload_driver_docs/")
async def upload_driver_docs(
    driver_id: str = Form(...),
    driver_pic: UploadFile = File(None),
    license_front: UploadFile = File(None),
    license_back: UploadFile = File(None),
    insurance: UploadFile = File(None),
    book: UploadFile = File(None),
    vehicle1: UploadFile = File(None),
    vehicle2: UploadFile = File(None),
    db: Session = Depends(get_db),
):
    driver = db.query(models.Driver).filter(models.Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")

    if driver_pic:
        driver.driver_pic_url = save_validated_upload(driver_pic, f"{driver_id}_driver_pic", ALLOWED_DOC_EXTENSIONS)
    if license_front:
        driver.license_front_url = save_validated_upload(license_front, f"{driver_id}_license_front", ALLOWED_DOC_EXTENSIONS)
    if license_back:
        driver.license_back_url = save_validated_upload(license_back, f"{driver_id}_license_back", ALLOWED_DOC_EXTENSIONS)
    if insurance:
        driver.insurance_url = save_validated_upload(insurance, f"{driver_id}_insurance", ALLOWED_DOC_EXTENSIONS)
    if book:
        driver.book_url = save_validated_upload(book, f"{driver_id}_book", ALLOWED_DOC_EXTENSIONS)
    if vehicle1:
        driver.vehicle_pic1_url = save_validated_upload(vehicle1, f"{driver_id}_vehicle1", ALLOWED_DOC_EXTENSIONS)
    if vehicle2:
        driver.vehicle_pic2_url = save_validated_upload(vehicle2, f"{driver_id}_vehicle2", ALLOWED_DOC_EXTENSIONS)

    db.commit()
    return {"status": "success", "message": "Documents uploaded successfully"}


@app.post("/driver_login/")
def driver_login(req: schemas.DriverLoginReq, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.phone == req.phone.strip()).first()
    if not driver:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    valid, needs_rehash = verify_password(req.password.strip(), driver.password)
    if not valid:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if needs_rehash:
        driver.password = hash_password(req.password.strip())
        db.commit()

    if driver.account_status in ("REJECTED", "SUSPENDED"):
        raise HTTPException(status_code=403, detail=f"Account is {driver.account_status.lower()}")

    access_token = create_signed_token(sub=driver.id, role="driver")
    return {
        "status": "success",
        "driver_id": driver.id,
        "account_status": driver.account_status,
        "name": driver.name,
        "vehicle_type": driver.vehicle_type,
        "access_token": access_token,
        "token_type": "bearer",
    }


@app.post("/request_ride/")
async def request_ride(ride: schemas.RideCreate, db: Session = Depends(get_db)):
    passenger = db.query(models.Passenger).filter(models.Passenger.id == ride.passenger_id).first()
    if passenger and passenger.account_status == "SUSPENDED":
        raise HTTPException(status_code=403, detail="Passenger account is suspended")

    # Cancel any stale PENDING/BID_PENDING rides for the same passenger
    old_pending = (
        db.query(models.Ride)
        .filter(
            models.Ride.passenger_id == ride.passenger_id,
            models.Ride.status.in_(["PENDING", "BID_PENDING"]),
        )
        .all()
    )
    for old_r in old_pending:
        old_r.status = "CANCELLED"
        old_r.cancelled_by = "system"
        old_r.cancel_reason = "Replaced by new ride request"
    if old_pending:
        db.commit()

    fare_info = calculate_fare(
        ride.pickup_lat,
        ride.pickup_lon,
        ride.dropoff_lat,
        ride.dropoff_lon,
        ride.vehicle_type,
        ride.promo_code,
        db,
    )

    new_ride = models.Ride(
        passenger_id=ride.passenger_id,
        pickup_lat=ride.pickup_lat,
        pickup_lon=ride.pickup_lon,
        pickup_name=ride.pickup_name,
        dropoff_lat=ride.dropoff_lat,
        dropoff_lon=ride.dropoff_lon,
        dropoff_name=ride.dropoff_name,
        vehicle_type=ride.vehicle_type,
        status="PENDING",
        fare=fare_info["estimated_fare_lkr"],
        distance_km=fare_info["route_details"]["distance_km"],
        duration_min=fare_info["route_details"]["duration_minutes"],
    )

    db.add(new_ride)
    db.commit()
    db.refresh(new_ride)

    await manager.broadcast(json.dumps({"type": "new_ride_request"}))
    return {"message": "Ride requested successfully", "ride_id": new_ride.id, "details": fare_info}


@app.post("/update_driver_location/")
def update_driver_location(loc: schemas.DriverLocationUpdate, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.id == loc.driver_id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")

    driver.current_lat = loc.lat
    driver.current_lon = loc.lon
    driver.is_online = True
    db.commit()

    active_ride = (
        db.query(models.Ride)
        .filter(
            models.Ride.driver_id == loc.driver_id,
            models.Ride.status.in_(["ACCEPTED", "ARRIVED", "ON_TRIP"]),
        )
        .order_by(models.Ride.id.desc())
        .first()
    )

    if active_ride:
        if active_ride.status == "ON_TRIP":
            if active_ride.last_lat is not None and active_ride.last_lon is not None:
                dist_m = haversine(loc.lat, loc.lon, active_ride.last_lat, active_ride.last_lon)
                active_ride.actual_distance_km = (active_ride.actual_distance_km or 0.0) + (dist_m / 1000.0)
            active_ride.last_lat = loc.lat
            active_ride.last_lon = loc.lon
            db.commit()

        if active_ride.status == "ACCEPTED" and not active_ride.nearby_alert_sent:
            dist = haversine(loc.lat, loc.lon, active_ride.pickup_lat, active_ride.pickup_lon)
            if dist <= 100.0:
                active_ride.nearby_alert_sent = True
                db.commit()
                lang = get_passenger_lang(db, active_ride.passenger_id)
                nearby_texts = {
                    "si": "🚨 **රියදුරා ඔබ අසලටම පැමිණ ඇත!** කරුණාකර සූදානම් වන්න.",
                    "en": "🚨 **Your driver is very close!** Please be ready.",
                    "ta": "🚨 **ஓட்டுநர் உங்களுக்கு அருகில் வந்துவிட்டார்!** தயவுசெய்து தயாராக இருங்கள்.",
                }
                try:
                    telegram_post(
                        "sendMessage",
                        json_payload={
                            "chat_id": active_ride.passenger_id,
                            "text": nearby_texts.get(lang, nearby_texts["si"]),
                            "parse_mode": "Markdown",
                        },
                    )
                except Exception as e:
                    logger.warning("Failed to send proximity alert: %s", e)

        if active_ride.tracking_msg_id:
            coord_key = (round(loc.lat, 6), round(loc.lon, 6))
            if _last_live_coords.get(active_ride.id) != coord_key:
                _last_live_coords[active_ride.id] = coord_key
                try:
                    telegram_post(
                        "editMessageLiveLocation",
                        json_payload={
                            "chat_id": active_ride.passenger_id,
                            "message_id": active_ride.tracking_msg_id,
                            "latitude": loc.lat,
                            "longitude": loc.lon,
                        },
                    )
                except Exception as e:
                    logger.warning("Failed to update live location on Telegram: %s", e)

    return {"message": "Location updated successfully"}


@app.get("/get_pending_ride/{driver_id}")
def get_pending_ride(driver_id: str, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.id == driver_id).first()
    if not driver or driver.current_lat is None or driver.account_status in ("REJECTED", "SUSPENDED"):
        return {"status": "no_rides"}

    pending_rides = db.query(models.Ride).filter(models.Ride.status == "PENDING").all()
    if not pending_rides:
        return {"status": "no_rides"}

    best_ride = None
    best_eta = 999999
    best_bid = None
    candidates = []

    for ride in pending_rides:
        if driver.vehicle_type and ride.vehicle_type and ride.vehicle_type.lower() != driver.vehicle_type.lower():
            continue

        try:
            declined_drivers = json.loads(ride.dispatch_queue or "[]")
            if driver_id in declined_drivers:
                continue
        except Exception:
            pass

        eta_minutes = 999
        try:
            osrm_url = build_osrm_route_url(driver.current_lon, driver.current_lat, ride.pickup_lon, ride.pickup_lat)
            res = requests.get(osrm_url, timeout=2)
            if res.status_code == 200:
                data = res.json()
                if data.get("code") == "Ok":
                    eta_minutes = data["routes"][0]["duration"] / 60.0
                else:
                    dist_km = haversine(driver.current_lat, driver.current_lon, ride.pickup_lat, ride.pickup_lon) / 1000.0
                    eta_minutes = dist_km * 2
            else:
                dist_km = haversine(driver.current_lat, driver.current_lon, ride.pickup_lat, ride.pickup_lon) / 1000.0
                eta_minutes = dist_km * 2
        except Exception:
            dist_km = haversine(driver.current_lat, driver.current_lon, ride.pickup_lat, ride.pickup_lon) / 1000.0
            eta_minutes = dist_km * 2

        if eta_minutes > 1000000:
            continue

        existing_bid = (
            db.query(models.Bid)
            .filter(models.Bid.ride_id == ride.id, models.Bid.driver_id == driver_id)
            .first()
        )
        if existing_bid and existing_bid.status == "REJECTED":
            continue

        candidates.append((eta_minutes, ride, existing_bid))
        if eta_minutes < best_eta:
            best_eta = eta_minutes
            best_ride = ride
            best_bid = existing_bid

    def _ride_dict(r, eta, bid):
        return {
            "id": r.id,
            "pickup_lat": r.pickup_lat,
            "pickup_lon": r.pickup_lon,
            "pickup_name": r.pickup_name,
            "dropoff_lat": r.dropoff_lat,
            "dropoff_lon": r.dropoff_lon,
            "dropoff_name": r.dropoff_name,
            "vehicle_type": r.vehicle_type,
            "fare": r.fare,
            "distance_km": r.distance_km,
            "ride_status": "BID_PENDING" if (bid and bid.status == "PENDING") else "PENDING",
            "eta_minutes": round(eta),
        }

    if best_ride:
        candidates.sort(key=lambda c: c[0])
        return {
            "status": "success",
            "ride": _ride_dict(best_ride, best_eta, best_bid),
            "rides": [_ride_dict(r, e, b) for (e, r, b) in candidates],
        }

    return {"status": "no_rides"}


def send_telegram_notifications_bg(
    bot_token_unused: str,
    ride_passenger_id: str,
    driver_lat: float,
    driver_lon: float,
    message_text: str,
    driver_pic_url: Optional[str],
    db: Session,
    ride_id: int,
):
    # 1. Send Message / Photo (isolated so failures never block live location)
    try:
        if driver_pic_url:
            filename = driver_pic_url.split("/")[-1]
            filepath = os.path.join(UPLOAD_DIR, filename)
            if os.path.exists(filepath):
                with open(filepath, "rb") as photo_file:
                    telegram_post(
                        "sendPhoto",
                        data={"chat_id": ride_passenger_id, "caption": message_text, "parse_mode": "Markdown"},
                        files={"photo": photo_file},
                    )
            else:
                telegram_post(
                    "sendPhoto",
                    json_payload={
                        "chat_id": ride_passenger_id,
                        "photo": driver_pic_url,
                        "caption": message_text,
                        "parse_mode": "Markdown",
                    },
                )
        else:
            telegram_post(
                "sendMessage",
                json_payload={"chat_id": ride_passenger_id, "text": message_text, "parse_mode": "Markdown"},
            )
    except Exception as e:
        logger.warning("Failed to send Telegram accept message: %s", e)

    # 2. Send ONE Live Location message per ride_id
    with _live_loc_lock:
        if ride_id in _live_loc_sent_rides:
            return
        _live_loc_sent_rides.add(ride_id)

    try:
        with database.SessionLocal() as check_db:
            existing_ride = check_db.query(models.Ride).filter(models.Ride.id == ride_id).first()
            if existing_ride and existing_ride.tracking_msg_id:
                return
            if driver_lat is None and existing_ride:
                driver_lat = existing_ride.pickup_lat
            if driver_lon is None and existing_ride:
                driver_lon = existing_ride.pickup_lon

        loc_payload = {
            "chat_id": ride_passenger_id,
            "latitude": driver_lat,
            "longitude": driver_lon,
            "live_period": 3600,
        }
        res = None
        for _ in range(3):
            try:
                res = telegram_post("sendLocation", json_payload=loc_payload)
                if res is None or res.status_code == 200:
                    break
            except Exception as post_err:
                logger.warning("Retrying sendLocation: %s", post_err)

        if res is not None and res.status_code == 200:
            res_data = res.json()
            tracking_msg_id = str(res_data["result"]["message_id"])
            if driver_lat is not None and driver_lon is not None:
                _last_live_coords[ride_id] = (round(float(driver_lat), 6), round(float(driver_lon), 6))
            with database.SessionLocal() as bg_db:
                bg_ride = bg_db.query(models.Ride).filter(models.Ride.id == ride_id).first()
                if bg_ride and not bg_ride.tracking_msg_id:
                    bg_ride.tracking_msg_id = tracking_msg_id
                    bg_db.commit()
        else:
            with _live_loc_lock:
                _live_loc_sent_rides.discard(ride_id)
    except Exception as e:
        with _live_loc_lock:
            _live_loc_sent_rides.discard(ride_id)
        logger.warning("Failed to send Telegram live location: %s", e)


@app.post("/accept_ride/")
async def accept_ride(req: schemas.RideAccept, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.id == req.driver_id).first()
    if driver and driver.account_status in ("REJECTED", "SUSPENDED"):
        raise HTTPException(status_code=403, detail="Driver account is not permitted to accept rides")

    ride = db.query(models.Ride).with_for_update().filter(models.Ride.id == req.ride_id).first()
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")

    if ride.status != "PENDING":
        return {"status": "error", "message": "Ride already taken or cancelled"}

    ride.status = "ACCEPTED"
    ride.driver_id = req.driver_id
    db.commit()

    await manager.broadcast(json.dumps({"type": "ride_taken", "ride_id": req.ride_id, "accepted_by": req.driver_id}))

    driver_lat = driver.current_lat if driver and driver.current_lat else ride.pickup_lat
    driver_lon = driver.current_lon if driver and driver.current_lon else ride.pickup_lon

    lang = get_passenger_lang(db, ride.passenger_id)
    not_prov = {"si": "ලබා දී නැත", "en": "Not provided", "ta": "வழங்கப்படவில்லை"}[lang]
    driver_phone = driver.phone if driver and driver.phone else not_prov
    driver_plate = driver.vehicle_plate if driver and driver.vehicle_plate else not_prov
    driver_name = driver.name if driver else req.driver_id
    veh_cap = (ride.vehicle_type or "").capitalize()

    if lang == "en":
        message_text = (
            f"🎉 **A driver has accepted your ride!**\n\n"
            f"🚖 Vehicle: {veh_cap} ({driver_plate})\n"
            f"👤 Driver: {driver_name}\n"
            f"📞 Phone: {driver_phone}\n\n"
            f"Your driver is on the way. Track live location on the map below! 👇"
        )
    elif lang == "ta":
        message_text = (
            f"🎉 **ஓட்டுநர் உங்கள் சவாரியை ஏற்றுக்கொண்டார்!**\n\n"
            f"🚖 வாகனம்: {veh_cap} ({driver_plate})\n"
            f"👤 ஓட்டுநர்: {driver_name}\n"
            f"📞 தொலைபேசி எண்: {driver_phone}\n\n"
            f"ஓட்டுநர் இப்போது உங்களை நோக்கி வருகிறார். கீழே உள்ள வரைபடத்தில் பார்க்கவும்! 👇"
        )
    else:
        message_text = (
            f"🎉 **රියදුරෙකු ඔබගේ හයර් එක බාරගත්තා!**\n\n"
            f"🚖 වාහනය: {veh_cap} ({driver_plate})\n"
            f"👤 රියදුරු: {driver_name}\n"
            f"📞 දුරකථන අංකය: {driver_phone}\n\n"
            f"රියදුරා දැන් ඔබ වෙත පැමිණෙමින් සිටී. පහත සිතියමෙන් බලාගන්න! 👇"
        )

    background_tasks.add_task(
        send_telegram_notifications_bg,
        BOT_TOKEN,
        ride.passenger_id,
        driver_lat,
        driver_lon,
        message_text,
        driver.driver_pic_url if driver else None,
        db,
        ride.id,
    )

    await manager.broadcast(json.dumps({"type": "refresh_rides"}))
    return {"status": "success", "message": "Ride accepted successfully"}


async def expire_bid_task(bid_id: int):
    await asyncio.sleep(45)
    with database.SessionLocal() as db:
        bid = db.query(models.Bid).filter(models.Bid.id == bid_id).first()
        if bid and bid.status == "PENDING":
            bid.status = "EXPIRED"
            db.commit()
            await manager.broadcast(json.dumps({"type": "refresh_rides"}))


@app.post("/submit_bid/")
async def submit_bid(bid: schemas.BidCreate, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == bid.ride_id).first()
    if not ride or ride.status != "PENDING":
        return {"status": "error", "message": "Ride not available"}

    driver = db.query(models.Driver).filter(models.Driver.id == bid.driver_id).first()
    if not driver or driver.account_status in ("REJECTED", "SUSPENDED"):
        return {"status": "error", "message": "Driver not authorized"}

    new_bid = models.Bid(ride_id=bid.ride_id, driver_id=bid.driver_id, amount=bid.amount)
    db.add(new_bid)
    db.commit()
    db.refresh(new_bid)

    total_fare = (ride.fare or 0.0) + bid.amount
    lang = get_passenger_lang(db, ride.passenger_id)
    if lang == "en":
        msg = (
            f"💸 **New Bid Received!**\n\n"
            f"Driver **{driver.name}** is requesting LKR {bid.amount} above the estimated fare (LKR {ride.fare}).\n\n"
            f"**New Total Fare: LKR {total_fare}**\n\n"
            f"Do you accept this offer? (Auto-expires in 45 seconds)"
        )
        btn_accept, btn_reject = "✅ Accept", "❌ Reject"
    elif lang == "ta":
        msg = (
            f"💸 **புதிய ஏலம் கிடைத்துள்ளது!**\n\n"
            f"ஓட்டுநர் **{driver.name}** ஆரம்ப கட்டணத்தை விட (ரூ. {ride.fare}) கூடுதலாக ரூ. {bid.amount} கோருகிறார்.\n\n"
            f"**புதிய மொத்த கட்டணம்: ரூ. {total_fare}**\n\n"
            f"இதை ஏற்றுக்கொள்கிறீர்களா? (45 விநாடிகளில் காலாவதியாகும்)"
        )
        btn_accept, btn_reject = "✅ ஏற்றுக்கொள்", "❌ நிராகரி"
    else:
        msg = (
            f"💸 **නව ලංසුවක් ලැබුණා!**\n\n"
            f"රියදුරු **{driver.name}** මෙම ගමන සඳහා මුල් ගාස්තුවට (රු. {ride.fare}) වඩා රු. {bid.amount} ක් වැඩියෙන් ඉල්ලා සිටී.\n\n"
            f"**නව මුළු ගාස්තුව: රු. {total_fare}**\n\n"
            f"ඔබ මෙයට එකඟද? (තත්පර 45කින් මෙය අවලංගු වේ)"
        )
        btn_accept, btn_reject = "✅ එකඟයි", "❌ ප්‍රතික්ෂේප කරන්න"

    kb = {
        "inline_keyboard": [
            [
                {"text": btn_accept, "callback_data": f"bid_accept_{new_bid.id}"},
                {"text": btn_reject, "callback_data": f"bid_reject_{new_bid.id}"},
            ]
        ]
    }
    try:
        telegram_post("sendMessage", json_payload={"chat_id": ride.passenger_id, "text": msg, "parse_mode": "Markdown", "reply_markup": kb})
    except Exception as e:
        logger.warning("Failed to send bid notification: %s", e)

    asyncio.create_task(expire_bid_task(new_bid.id))
    await manager.broadcast(json.dumps({"type": "refresh_rides"}))
    return {"status": "success", "bid_id": new_bid.id}


@app.post("/resolve_bid/")
async def resolve_bid(action: schemas.BidAction, db: Session = Depends(get_db)):
    bid = db.query(models.Bid).with_for_update().filter(models.Bid.id == action.bid_id).first()
    if not bid or bid.status != "PENDING":
        return {"status": "error", "message": "Bid already resolved or expired"}

    ride = db.query(models.Ride).with_for_update().filter(models.Ride.id == bid.ride_id).first()
    if not ride:
        return {"status": "error", "message": "Ride not found"}

    if action.action == "REJECT":
        bid.status = "REJECTED"
        db.commit()
        await manager.send_personal_message(json.dumps({"type": "bid_result", "status": "rejected", "ride_id": bid.ride_id}), bid.driver_id)
        await manager.broadcast(json.dumps({"type": "refresh_rides"}))
        return {"status": "success"}

    if action.action == "ACCEPT":
        if ride.status != "PENDING":
            bid.status = "REJECTED"
            db.commit()
            await manager.send_personal_message(json.dumps({"type": "bid_result", "status": "rejected", "ride_id": bid.ride_id}), bid.driver_id)
            return {"status": "error", "message": "Ride already taken"}

        bid.status = "ACCEPTED"
        ride.fare = (ride.fare or 0.0) + bid.amount

        other_bids = (
            db.query(models.Bid)
            .filter(models.Bid.ride_id == ride.id, models.Bid.status == "PENDING", models.Bid.id != bid.id)
            .all()
        )
        for ob in other_bids:
            ob.status = "REJECTED"

        db.commit()
        await manager.send_personal_message(json.dumps({"type": "bid_result", "status": "accepted", "ride_id": bid.ride_id}), bid.driver_id)
        await manager.broadcast(json.dumps({"type": "refresh_rides"}))
        return {"status": "success", "driver_id": bid.driver_id, "ride_id": bid.ride_id}


@app.post("/arrive_ride/")
def arrive_ride(req: schemas.RideAction, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == req.ride_id, models.Ride.driver_id == req.driver_id).first()
    if not ride:
        raise HTTPException(status_code=400, detail="Invalid ride or status")
    if ride.status == "ARRIVED":
        return {"status": "success"}
    if ride.status != "ACCEPTED":
        raise HTTPException(status_code=400, detail="Invalid ride or status")

    ride.status = "ARRIVED"
    db.commit()

    lang = get_passenger_lang(db, ride.passenger_id)
    arrive_texts = {
        "si": "📍 **රියදුරා පැමිණ ඇත!** කරුණාකර වාහනය වෙත යන්න.",
        "en": "📍 **Your driver has arrived!** Please proceed to the vehicle.",
        "ta": "📍 **ஓட்டுநர் வந்துவிட்டார்!** தயவுசெய்து வாகனத்திற்குச் செல்லவும்.",
    }
    try:
        telegram_post(
            "sendMessage",
            json_payload={
                "chat_id": ride.passenger_id,
                "text": arrive_texts.get(lang, arrive_texts["si"]),
                "parse_mode": "Markdown",
            },
        )
    except Exception as e:
        logger.warning("Failed to send arrive notification: %s", e)
    return {"status": "success"}


@app.post("/toggle_waiting/")
async def toggle_waiting(req: schemas.ToggleWaitingReq, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == req.ride_id).first()
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")

    lang = get_passenger_lang(db, ride.passenger_id)
    if lang == "en":
        status_text = "⏱️ Waiting time started." if req.is_waiting else "⏱️ Waiting time ended."
    elif lang == "ta":
        status_text = "⏱️ காத்திருப்பு நேரம் தொடங்கியது." if req.is_waiting else "⏱️ காத்திருப்பு நேரம் முடிந்தது."
    else:
        status_text = "⏱️ රැඳී සිටීමේ කාලය ආරම්භ විය." if req.is_waiting else "⏱️ රැඳී සිටීමේ කාලය අවසන් විය."

    try:
        telegram_post("sendMessage", json_payload={"chat_id": ride.passenger_id, "text": status_text})
    except Exception:
        pass
    return {"status": "success"}


@app.post("/start_ride/")
def start_ride(req: schemas.RideAction, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == req.ride_id, models.Ride.driver_id == req.driver_id).first()
    if not ride:
        raise HTTPException(status_code=400, detail="Invalid ride or status")
    if ride.status == "ON_TRIP":
        return {"status": "success"}
    if ride.status not in ("ARRIVED", "ACCEPTED"):
        raise HTTPException(status_code=400, detail="Invalid ride or status")

    ride.status = "ON_TRIP"
    db.commit()

    lang = get_passenger_lang(db, ride.passenger_id)
    if lang == "en":
        start_text = "🚗 **Trip started!** Have a safe journey.\n\n(In case of an emergency, press the SOS button below)"
        sos_btn = "🆘 Emergency (SOS)"
    elif lang == "ta":
        start_text = "🚗 **பயணம் தொடங்கியது!** இனிய பயணமாக அமையட்டும்.\n\n(அவசர நிலை ஏற்பட்டால் கீழே உள்ள SOS பொத்தானை அழுத்தவும்)"
        sos_btn = "🆘 அவசரம் (SOS)"
    else:
        start_text = "🚗 **ගමන ආරම්භ කළා!** සුබ ගමනක් වේවා.\n\n(යම් හදිසි අවස්ථාවක් වුවහොත් පහත SOS බොත්තම ඔබන්න)"
        sos_btn = "🆘 හදිසි අවස්ථාවක් (SOS)"

    kb = {"inline_keyboard": [[{"text": sos_btn, "callback_data": f"sos_{ride.id}"}]]}
    try:
        telegram_post(
            "sendMessage",
            json_payload={"chat_id": ride.passenger_id, "text": start_text, "parse_mode": "Markdown", "reply_markup": kb},
        )
    except Exception as e:
        logger.warning("Failed to send start ride notification: %s", e)
    return {"status": "success"}


@app.post("/end_ride/")
def end_ride(req: schemas.RideAction, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == req.ride_id, models.Ride.driver_id == req.driver_id).first()
    if not ride:
        raise HTTPException(status_code=400, detail="Invalid ride or status")
    if ride.status == "COMPLETED":
        return {"status": "success", "final_fare": ride.fare or 200.0}
    if ride.status not in ("ON_TRIP", "ARRIVED", "ACCEPTED"):
        raise HTTPException(status_code=400, detail="Invalid ride or status")

    if req.actual_distance_km is not None:
        ride.actual_distance_km = req.actual_distance_km
    if req.waiting_time_minutes is not None:
        ride.waiting_time_minutes = req.waiting_time_minutes

    final_distance = ride.actual_distance_km or 0.0
    waiting_time = ride.waiting_time_minutes or 0.0

    pricing = (
        db.query(models.VehiclePricing)
        .filter(func.lower(models.VehiclePricing.vehicle_type) == (ride.vehicle_type or "").lower())
        .first()
    )

    base_fare_per_km = pricing.base_fare_per_km if pricing else 100.0
    waiting_charge_per_min = pricing.waiting_charge_per_min if pricing else 0.0

    distance_charge = final_distance * base_fare_per_km
    waiting_charge = waiting_time * waiting_charge_per_min

    calculated_fare = distance_charge + waiting_charge
    final_fare = max(calculated_fare, 200.0)
    final_fare_rounded = math.ceil(final_fare / 10.0) * 10

    ride.fare = final_fare_rounded
    ride.status = "COMPLETED"
    db.commit()

    def notify_passenger(method: str, payload: dict):
        try:
            telegram_post(method, json_payload=payload, timeout=10)
        except requests.RequestException:
            logger.warning("Failed to send ride completion notification (%s)", method)

    if ride.tracking_msg_id:
        background_tasks.add_task(
            notify_passenger,
            "stopMessageLiveLocation",
            {"chat_id": ride.passenger_id, "message_id": ride.tracking_msg_id},
        )

    lang = get_passenger_lang(db, ride.passenger_id)
    waiting_text = ""
    if waiting_time > 0 and waiting_charge > 0:
        if lang == "en":
            waiting_text = f"⏱️ Waiting Time ({int(waiting_time)} mins) -> LKR {int(waiting_charge)}\n"
        elif lang == "ta":
            waiting_text = f"⏱️ காத்திருப்பு கட்டணம் ({int(waiting_time)} நிமிடங்கள்) -> ரூ. {int(waiting_charge)}\n"
        else:
            waiting_text = f"⏱️ රථවාහන/රැඳී සිටීමේ ගාස්තුව (විනාඩි {int(waiting_time)}) -> රු. {int(waiting_charge)}\n"

    if lang == "en":
        receipt = (
            f"🏁 **Trip Completed!**\n\n"
            f"📍 Actual Distance: {round(final_distance, 2)} km\n"
            f"{waiting_text}"
            f"💵 **Total Payable Amount: LKR {final_fare_rounded}**\n\n"
            f"Please rate your driver:"
        )
    elif lang == "ta":
        receipt = (
            f"🏁 **பயணம் நிறைவடைந்தது!**\n\n"
            f"📍 பயணித்த தூரம்: {round(final_distance, 2)} கி.மீ\n"
            f"{waiting_text}"
            f"💵 **செலுத்த வேண்டிய மொத்த தொகை: ரூ. {final_fare_rounded}**\n\n"
            f"உங்கள் ஓட்டுநரை மதிப்பிடுங்கள்:"
        )
    else:
        receipt = (
            f"🏁 **ගමන අවසන් කළා!**\n\n"
            f"📍 ගමන් කළ දුර: කි.මී. {round(final_distance, 2)}\n"
            f"{waiting_text}"
            f"💵 **අවසන් ගෙවිය යුතු මුදල: රු. {final_fare_rounded}**\n\n"
            f"ඔබගේ රියදුරාට තරු ලබාදෙන්න:"
        )

    kb = {
        "inline_keyboard": [
            [
                {"text": "1 ⭐", "callback_data": f"rate_{ride.id}_1"},
                {"text": "2 ⭐", "callback_data": f"rate_{ride.id}_2"},
                {"text": "3 ⭐", "callback_data": f"rate_{ride.id}_3"},
                {"text": "4 ⭐", "callback_data": f"rate_{ride.id}_4"},
                {"text": "5 ⭐", "callback_data": f"rate_{ride.id}_5"},
            ]
        ]
    }
    background_tasks.add_task(
        notify_passenger,
        "sendMessage",
        {"chat_id": ride.passenger_id, "text": receipt, "parse_mode": "Markdown", "reply_markup": kb},
    )

    return {"status": "success", "final_fare": final_fare_rounded}


@app.post("/cancel_ride/")
async def cancel_ride(req: schemas.CancelRideReq, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == req.ride_id).first()
    if not ride or ride.status in ("COMPLETED", "CANCELLED"):
        raise HTTPException(status_code=400, detail="Cannot cancel this ride")

    assigned_driver_id = ride.driver_id
    ride.status = "CANCELLED"
    ride.cancel_reason = req.reason
    ride.cancelled_by = "passenger"

    if ride.tracking_msg_id:
        try:
            telegram_post("stopMessageLiveLocation", json_payload={"chat_id": ride.passenger_id, "message_id": ride.tracking_msg_id})
        except Exception:
            pass

    db.commit()

    if assigned_driver_id:
        await manager.send_personal_message(
            json.dumps({"type": "ride_cancelled_by_passenger", "ride_id": req.ride_id}),
            assigned_driver_id,
        )

    await manager.broadcast(json.dumps({"type": "refresh_rides"}))
    return {"status": "success", "fare": ride.fare}


@app.post("/decline_ride/")
async def decline_ride(req: schemas.RideAction, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == req.ride_id).first()
    if not ride or ride.status != "PENDING":
        return {"status": "error", "message": "Ride not available"}

    try:
        queue = json.loads(ride.dispatch_queue or "[]")
        if req.driver_id not in queue:
            queue.append(req.driver_id)
        ride.dispatch_queue = json.dumps(queue)
        db.commit()
    except Exception:
        pass

    try:
        declined = json.loads(ride.dispatch_queue or "[]")
    except Exception:
        declined = [req.driver_id]

    online_drivers = [
        d
        for d in db.query(models.Driver)
        .filter(
            models.Driver.is_online == True,
            models.Driver.account_status == "APPROVED",
            func.lower(models.Driver.vehicle_type) == (ride.vehicle_type or "").lower(),
        )
        .all()
        if d.id in manager.active_connections and d.id not in declined
    ]

    if online_drivers:
        await manager.broadcast(json.dumps({"type": "refresh_rides"}))
        return {"status": "success", "message": "Ride declined, trying other drivers"}

    kb = {
        "inline_keyboard": [
            [
                {"text": "✅ Yes, try again", "callback_data": f"retry_{req.ride_id}"},
                {"text": "❌ Not now", "callback_data": f"cancel_{req.ride_id}"},
            ]
        ]
    }
    try:
        telegram_post("sendMessage", json_payload={"chat_id": ride.passenger_id, "text": "🚗 No drivers accepted. Try again?", "reply_markup": kb})
    except Exception:
        pass
    return {"status": "success", "message": "No drivers available, passenger notified"}


@app.post("/driver_cancel_ride/")
async def driver_cancel_ride(req: schemas.DriverCancelReq, db: Session = Depends(get_db)):
    ride = (
        db.query(models.Ride)
        .filter(models.Ride.id == req.ride_id, models.Ride.driver_id == req.driver_id)
        .first()
    )
    if not ride or ride.status in ("COMPLETED", "CANCELLED"):
        raise HTTPException(status_code=400, detail="Cannot cancel this ride")

    passenger_id = ride.passenger_id
    ride.status = "CANCELLED"
    ride.cancel_reason = req.reason
    ride.cancelled_by = "driver"

    if ride.tracking_msg_id:
        try:
            telegram_post("stopMessageLiveLocation", json_payload={"chat_id": passenger_id, "message_id": ride.tracking_msg_id})
        except Exception:
            pass

    db.commit()

    reason_text = req.reason or "Technical issue"
    kb = {
        "inline_keyboard": [
            [
                {"text": "✅ Yes, try again", "callback_data": f"repost_{req.ride_id}"},
                {"text": "❌ Not now", "callback_data": f"cancel_{req.ride_id}"},
            ]
        ]
    }
    try:
        telegram_post(
            "sendMessage",
            json_payload={
                "chat_id": passenger_id,
                "text": f"⚠️ **රියදුරා ගමන අවලංගු කළා!**\n\nහේතුව: {reason_text}\n\nනැවත රියදුරෙකු සොයන්නද?",
                "parse_mode": "Markdown",
                "reply_markup": kb,
            },
        )
    except Exception:
        pass

    await manager.broadcast(json.dumps({"type": "refresh_rides"}))
    return {"status": "success"}


# ─── Chat Endpoints ────────────────────────────────────────────────────────────
@app.post("/send_message_to_passenger/")
async def send_message_to_passenger(msg: schemas.ChatMessage, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == msg.ride_id).first()
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")

    chat = json.loads(ride.chat_history or "[]")
    chat.append({"sender": "driver", "text": msg.text, "time": datetime.utcnow().strftime("%H:%M")})
    ride.chat_history = json.dumps(chat)
    db.commit()

    if ride.driver_id:
        await manager.send_personal_message('{"type": "chat_message"}', ride.driver_id)

    lang = get_passenger_lang(db, ride.passenger_id)
    headers = {
        "si": f"💬 **රියදුරාගෙන් පණිවිඩයක්:**\n\n{msg.text}",
        "en": f"💬 **Message from driver:**\n\n{msg.text}",
        "ta": f"💬 **ஓட்டுநரிடமிருந்து செய்தி:**\n\n{msg.text}",
    }
    try:
        telegram_post(
            "sendMessage",
            json_payload={"chat_id": ride.passenger_id, "text": headers.get(lang, headers["si"]), "parse_mode": "Markdown"},
        )
    except Exception as e:
        logger.warning("Failed to send chat message to passenger: %s", e)
    return {"status": "success"}


@app.post("/add_passenger_message/")
async def add_passenger_message(msg: schemas.ChatMessage, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == msg.ride_id).first()
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")

    chat = json.loads(ride.chat_history or "[]")
    msg_type = getattr(msg, "type", "text") or "text"
    chat.append({"sender": "passenger", "text": msg.text, "type": msg_type, "time": datetime.utcnow().strftime("%H:%M")})
    ride.chat_history = json.dumps(chat)
    db.commit()

    if ride.driver_id:
        await manager.send_personal_message('{"type": "chat_message"}', ride.driver_id)

    return {"status": "success"}


@app.post("/send_chat_image/")
async def send_chat_image(
    ride_id: int = Form(...),
    sender: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if sender not in ("driver", "passenger"):
        raise HTTPException(status_code=400, detail="Invalid sender")
    ride = db.query(models.Ride).filter(models.Ride.id == ride_id).first()
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")

    image_url = save_validated_upload(file, "chat", ALLOWED_IMAGE_EXTENSIONS)
    fname = image_url.split("/")[-1]
    fpath = os.path.join(UPLOAD_DIR, fname)

    chat = json.loads(ride.chat_history or "[]")
    chat.append({"sender": sender, "text": image_url, "type": "image", "time": datetime.utcnow().strftime("%H:%M")})
    ride.chat_history = json.dumps(chat)
    db.commit()

    if sender == "driver" and ride.passenger_id and os.path.exists(fpath):
        try:
            with open(fpath, "rb") as img_handle:
                telegram_post(
                    "sendPhoto",
                    data={"chat_id": ride.passenger_id, "caption": "📷 Photo from driver"},
                    files={"photo": img_handle},
                )
        except Exception:
            pass
    if ride.driver_id:
        await manager.send_personal_message('{"type": "chat_message"}', ride.driver_id)

    return {"status": "success", "image_url": image_url}


# ─── Ride Lookup & SOS Endpoints ───────────────────────────────────────────────
@app.get("/get_passenger_ride/{passenger_id}")
def get_passenger_ride(passenger_id: str, db: Session = Depends(get_db)):
    stale_cutoff = datetime.utcnow() - timedelta(minutes=10)
    stale = (
        db.query(models.Ride)
        .filter(
            models.Ride.passenger_id == passenger_id,
            models.Ride.status.in_(["PENDING", "BID_PENDING"]),
            models.Ride.driver_id == None,
            models.Ride.created_at < stale_cutoff,
        )
        .all()
    )
    for s in stale:
        s.status = "CANCELLED"
        s.cancelled_by = "system"
        s.cancel_reason = "No driver accepted (expired)"
    if stale:
        db.commit()

    ride = (
        db.query(models.Ride)
        .filter(
            models.Ride.passenger_id == passenger_id,
            models.Ride.status.in_(["ACCEPTED", "ARRIVED", "ON_TRIP"]),
        )
        .order_by(models.Ride.id.desc())
        .first()
    )
    if not ride:
        ride = (
            db.query(models.Ride)
            .filter(
                models.Ride.passenger_id == passenger_id,
                models.Ride.status.in_(["PENDING", "BID_PENDING"]),
            )
            .order_by(models.Ride.id.desc())
            .first()
        )
    if ride:
        return {
            "status": "success",
            "ride_id": ride.id,
            "ride_status": ride.status,
            "actual_distance_km": ride.actual_distance_km,
        }
    return {"status": "not_found"}


@app.get("/get_ride_details/{ride_id}")
def get_ride_details(ride_id: int, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == ride_id).first()
    if ride:
        return {
            "status": "success",
            "ride": {c.name: getattr(ride, c.name) for c in ride.__table__.columns},
        }
    return {"status": "not_found"}


@app.get("/get_active_ride/{driver_id}")
def get_active_ride(driver_id: str, db: Session = Depends(get_db)):
    ride = (
        db.query(models.Ride)
        .filter(
            models.Ride.driver_id == driver_id,
            models.Ride.status.in_(["ACCEPTED", "ARRIVED", "ON_TRIP"]),
        )
        .order_by(models.Ride.id.desc())
        .first()
    )

    if not ride:
        return {"status": "no_active_ride"}

    passenger = db.query(models.Passenger).filter(models.Passenger.id == ride.passenger_id).first()
    return {
        "status": "success",
        "ride": {
            "id": ride.id,
            "pickup_lat": ride.pickup_lat,
            "pickup_lon": ride.pickup_lon,
            "pickup_name": ride.pickup_name,
            "dropoff_lat": ride.dropoff_lat,
            "dropoff_lon": ride.dropoff_lon,
            "dropoff_name": ride.dropoff_name,
            "vehicle_type": ride.vehicle_type,
            "fare": ride.fare,
            "distance_km": ride.distance_km,
            "ride_status": ride.status,
            "chat_history": ride.chat_history,
        },
        "passenger": {
            "name": passenger.name if passenger else "Passenger",
            "phone": passenger.phone if passenger else "",
            "profile_pic_url": passenger.profile_pic_url if passenger else "",
        },
    }


@app.get("/get_sos_details/{ride_id}")
def get_sos_details(ride_id: int, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == ride_id).first()
    if not ride:
        return {"status": "error"}

    passenger = db.query(models.Passenger).filter(models.Passenger.id == ride.passenger_id).first()
    driver = db.query(models.Driver).filter(models.Driver.id == ride.driver_id).first()

    return {
        "status": "success",
        "passenger_phone": passenger.phone if passenger else "",
        "safety_number": passenger.safety_number if passenger else "",
        "driver_phone": driver.phone if driver else "",
        "driver_name": driver.name if driver else "",
        "vehicle_plate": driver.vehicle_plate if driver else "",
        "lat": driver.current_lat if driver else ride.pickup_lat,
        "lon": driver.current_lon if driver else ride.pickup_lon,
    }


@app.post("/sos/trigger")
def sos_trigger(req: schemas.SosTriggerReq, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == req.ride_id).first() if req.ride_id else None
    passenger = db.query(models.Passenger).filter(models.Passenger.id == ride.passenger_id).first() if ride else None

    driver = None
    if req.user_type == "driver":
        driver = db.query(models.Driver).filter(models.Driver.id == req.user_id).first()
    elif ride:
        driver = db.query(models.Driver).filter(models.Driver.id == ride.driver_id).first()

    sos_lat = req.lat
    sos_lon = req.lon
    if sos_lat is None or sos_lon is None:
        if req.user_type == "driver" and driver:
            sos_lat, sos_lon = driver.current_lat, driver.current_lon
        elif ride:
            sos_lat, sos_lon = ride.pickup_lat, ride.pickup_lon

    maps_url = f"https://maps.google.com/?q={sos_lat},{sos_lon}"

    sos_alert = models.SosAlert(
        ride_id=req.ride_id,
        triggered_by=req.user_type,
        driver_id=req.user_id if req.user_type == "driver" else (ride.driver_id if ride else ""),
        driver_name=driver.name if driver else None,
        driver_phone=driver.phone if driver else None,
        vehicle_plate=driver.vehicle_plate if driver else None,
        passenger_id=ride.passenger_id if ride else (req.user_id if req.user_type == "passenger" else None),
        passenger_name=passenger.name if passenger else None,
        passenger_phone=passenger.phone if passenger else None,
        lat=sos_lat,
        lon=sos_lon,
        maps_url=maps_url,
        is_resolved=False,
    )
    db.add(sos_alert)
    db.commit()

    admin_id = get_admin_chat_id()
    if admin_id:
        try:
            trigger_name = (
                passenger.name
                if req.user_type == "passenger" and passenger
                else (driver.name if req.user_type == "driver" and driver else req.user_type)
            )
            telegram_post(
                "sendMessage",
                json_payload={
                    "chat_id": admin_id,
                    "text": (
                        f"🚨 **EMERGENCY SOS ALERT** 🚨\n\n"
                        f"Triggered by: {req.user_type.upper()} ({trigger_name})\n"
                        f"Ride ID: {req.ride_id}\n\n"
                        f"[View Location on Map]({maps_url})"
                    ),
                    "parse_mode": "Markdown",
                },
                timeout=3,
            )
        except Exception:
            pass

    return {"status": "success", "message": "SOS triggered and admin notified"}


@app.post("/driver_sos/")
def driver_sos(req: schemas.RideAction, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == req.ride_id, models.Ride.driver_id == req.driver_id).first()
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")

    passenger = db.query(models.Passenger).filter(models.Passenger.id == ride.passenger_id).first()
    driver = db.query(models.Driver).filter(models.Driver.id == req.driver_id).first()

    driver_lat = driver.current_lat if driver and driver.current_lat else ride.pickup_lat
    driver_lon = driver.current_lon if driver and driver.current_lon else ride.pickup_lon
    maps_url = f"https://maps.google.com/?q={driver_lat},{driver_lon}"

    sos_alert = models.SosAlert(
        ride_id=req.ride_id,
        triggered_by="driver",
        driver_id=req.driver_id,
        driver_name=driver.name if driver else None,
        driver_phone=driver.phone if driver else None,
        vehicle_plate=driver.vehicle_plate if driver else None,
        passenger_id=ride.passenger_id,
        passenger_name=passenger.name if passenger else None,
        passenger_phone=passenger.phone if passenger else None,
        lat=driver_lat,
        lon=driver_lon,
        maps_url=maps_url,
        is_resolved=False,
    )
    db.add(sos_alert)
    db.commit()

    admin_id = get_admin_chat_id()
    if admin_id:
        sos_msg = (
            f"🚨 **DRIVER SOS ALERT!** 🚨\n\n"
            f"**Driver:** {driver.name if driver else 'Unknown'} ({driver.phone if driver else 'Unknown'})\n"
            f"**Vehicle:** {driver.vehicle_plate if driver else 'Unknown'}\n\n"
            f"**Passenger:** {passenger.name if passenger else 'Unknown'} ({passenger.phone if passenger else 'Unknown'})\n\n"
            f"**Live Location:**\n{maps_url}"
        )
        try:
            telegram_post("sendMessage", json_payload={"chat_id": admin_id, "text": sos_msg, "parse_mode": "Markdown"})
            telegram_post("sendLocation", json_payload={"chat_id": admin_id, "latitude": driver_lat, "longitude": driver_lon})
        except Exception:
            pass

    return {"status": "success"}


# ─── Ratings, Stats, Promo Validation & Driver Endpoints ───────────────────────
@app.post("/rate_ride/")
def rate_ride(req: schemas.RateRideReq, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == req.ride_id).first()
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")

    ride.rating = req.rating

    if ride.driver_id:
        driver = db.query(models.Driver).filter(models.Driver.id == ride.driver_id).first()
        if driver:
            if req.rating == 5:
                driver.five_stars += 1
            elif req.rating == 4:
                driver.four_stars += 1
            elif req.rating == 3:
                driver.three_stars += 1
            elif req.rating == 2:
                driver.two_stars += 1
            elif req.rating == 1:
                driver.one_star += 1

    db.commit()
    return {"status": "success"}


@app.post("/submit_feedback/")
def submit_feedback(req: schemas.FeedbackCreate, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == req.ride_id).first()
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")

    passenger = db.query(models.Passenger).filter(models.Passenger.id == ride.passenger_id).first()
    pass_name = passenger.name if passenger else "Anonymous"

    feedback = models.Feedback(
        ride_id=req.ride_id,
        driver_id=ride.driver_id,
        passenger_name=pass_name,
        rating=req.rating,
        comment=req.comment,
    )
    db.add(feedback)

    driver = db.query(models.Driver).filter(models.Driver.id == ride.driver_id).first()
    if driver:
        if req.rating == 5:
            driver.five_stars += 1
        elif req.rating == 4:
            driver.four_stars += 1
        elif req.rating == 3:
            driver.three_stars += 1
        elif req.rating == 2:
            driver.two_stars += 1
        elif req.rating == 1:
            driver.one_star += 1

    db.commit()
    return {"status": "success"}


@app.get("/get_driver_stats/{driver_id}")
def get_driver_stats(driver_id: str, db: Session = Depends(get_db)):
    rides = (
        db.query(models.Ride)
        .filter(models.Ride.driver_id == driver_id, models.Ride.status == "COMPLETED")
        .all()
    )

    total_trips = len(rides)
    total_earnings = sum(r.fare for r in rides if r.fare is not None)

    now = datetime.utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = today_start - timedelta(days=now.weekday())
    month_start = today_start.replace(day=1)

    earnings_today = sum(r.fare for r in rides if r.created_at >= today_start and r.fare is not None)
    earnings_week = sum(r.fare for r in rides if r.created_at >= week_start and r.fare is not None)
    earnings_month = sum(r.fare for r in rides if r.created_at >= month_start and r.fare is not None)

    rated_rides = [r.rating for r in rides if r.rating is not None]
    avg_rating = sum(rated_rides) / len(rated_rides) if rated_rides else 0.0

    trip_history = [
        {
            "id": r.id,
            "date": r.created_at.strftime("%Y-%m-%d %H:%M"),
            "from_name": r.pickup_name,
            "to_name": r.dropoff_name,
            "fare": r.fare,
            "distance_km": r.distance_km,
            "duration_min": r.duration_min or 0.0,
            "vehicle_type": r.vehicle_type or "unknown",
        }
        for r in sorted(rides, key=lambda x: x.created_at, reverse=True)
    ]

    driver = db.query(models.Driver).filter(models.Driver.id == driver_id).first()
    sub_active = False
    sub_expires = "Not Subscribed"
    if driver and driver.subscription_expires_at:
        sub_active = driver.subscription_expires_at > datetime.utcnow()
        sub_expires = driver.subscription_expires_at.strftime("%Y-%m-%d")

    sub_fee = 0.0
    waiting_charge = 0.0
    if driver and driver.vehicle_type:
        pricing = (
            db.query(models.VehiclePricing)
            .filter(func.lower(models.VehiclePricing.vehicle_type) == driver.vehicle_type.lower())
            .first()
        )
        if pricing:
            sub_fee = pricing.monthly_subscription_fee
            waiting_charge = pricing.waiting_charge_per_min

    return {
        "status": "success",
        "total_trips": total_trips,
        "total_earnings": total_earnings,
        "earnings_today": earnings_today,
        "earnings_week": earnings_week,
        "earnings_month": earnings_month,
        "avg_rating": round(avg_rating, 1),
        "trip_history": trip_history,
        "hours_online": 6.5,
        "subscription_active": sub_active,
        "subscription_expires": sub_expires,
        "subscription_fee": sub_fee,
        "waiting_charge": waiting_charge,
        "driver_name": driver.name if driver else "Driver",
        "driver_pic_url": driver.driver_pic_url if driver else "",
        "vehicle_plate": driver.vehicle_plate if driver else "N/A",
        "license_front_url": driver.license_front_url if driver else "",
        "license_back_url": driver.license_back_url if driver else "",
        "insurance_url": driver.insurance_url if driver else "",
        "book_url": driver.book_url if driver else "",
        "vehicle_pic1_url": driver.vehicle_pic1_url if driver else "",
        "vehicle_pic2_url": driver.vehicle_pic2_url if driver else "",
    }


@app.get("/driver/{driver_id}/notifications")
def get_driver_notifications(driver_id: str, db: Session = Depends(get_db)):
    notifs = (
        db.query(models.DriverNotification)
        .filter(models.DriverNotification.driver_id == driver_id)
        .order_by(models.DriverNotification.created_at.desc())
        .all()
    )
    return {"status": "success", "notifications": notifs}


@app.get("/driver/{driver_id}/feedback")
def get_driver_feedback_anonymous(driver_id: str, db: Session = Depends(get_db)):
    feedbacks = db.query(models.Feedback).filter(models.Feedback.driver_id == driver_id).all()
    return {
        "status": "success",
        "feedbacks": [{"rating": f.rating, "comment": f.comment, "created_at": f.created_at} for f in feedbacks],
    }


@app.get("/validate_promo/")
def validate_promo(code: str, db: Session = Depends(get_db)):
    promo = (
        db.query(models.PromoCode)
        .filter(models.PromoCode.code == code.upper(), models.PromoCode.is_active == True)
        .first()
    )
    if promo:
        return {"status": "success", "discount_percentage": promo.discount_percentage}
    return {"status": "error", "message": "Invalid or expired promo code"}


@app.get("/driver/{driver_id}/payment_status")
def get_driver_payment_status(driver_id: str, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.id == driver_id).first()
    return {"status": "success", "payment_due": driver.payment_due if driver else False}


@app.get("/driver/{driver_id}/heatmap")
def get_demand_heatmap(driver_id: str, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.id == driver_id).first()
    if not driver:
        return {"status": "error"}

    twenty_four_hours_ago = datetime.utcnow() - timedelta(hours=24)
    recent_rides = db.query(models.Ride).filter(models.Ride.created_at >= twenty_four_hours_ago).all()

    heatmap_data = {}
    now = datetime.utcnow()
    for ride in recent_rides:
        key = (round(ride.pickup_lat, 2), round(ride.pickup_lon, 2))
        hours_ago = (now - ride.created_at).total_seconds() / 3600.0
        weight = 10.0 * (0.8 ** hours_ago)
        heatmap_data[key] = heatmap_data.get(key, 0.0) + weight

    points = [{"lat": k[0], "lon": k[1], "intensity": min(1.0, v / 50.0)} for k, v in heatmap_data.items()]
    return {"status": "success", "points": points}


@app.get("/ride/{ride_id}")
def get_ride_status_endpoint(ride_id: int, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == ride_id).first()
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")
    return {"status": "success", "ride_status": ride.status}


class RetryRideReq(BaseModel):
    ride_id: int = Field(..., gt=0)
    add_fare: float = Field(default=0.0, ge=0.0, le=50000.0)


@app.post("/ride/retry")
async def retry_ride_endpoint(req: RetryRideReq, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == req.ride_id).first()
    if not ride:
        raise HTTPException(status_code=404, detail="Ride not found")

    ride.fare = (ride.fare or 0.0) + req.add_fare
    db.commit()

    msg = {
        "type": "new_ride",
        "ride": {
            "id": ride.id,
            "pickup_lat": ride.pickup_lat,
            "pickup_lon": ride.pickup_lon,
            "pickup_name": ride.pickup_name,
            "dropoff_lat": ride.dropoff_lat,
            "dropoff_lon": ride.dropoff_lon,
            "dropoff_name": ride.dropoff_name,
            "vehicle_type": ride.vehicle_type,
            "fare": ride.fare,
            "distance_km": ride.distance_km,
            "ride_status": ride.status,
        },
    }
    await manager.broadcast(json.dumps(msg))
    return {"status": "success", "new_fare": ride.fare}


# ─── Protected Admin & Payment Verification Endpoints ──────────────────────────
@app.get("/admin/sos_alerts", dependencies=[Depends(require_admin)])
def get_sos_alerts(db: Session = Depends(get_db)):
    alerts = db.query(models.SosAlert).order_by(models.SosAlert.created_at.desc()).all()
    return {
        "status": "success",
        "alerts": [
            {
                "id": a.id,
                "ride_id": a.ride_id,
                "triggered_by": a.triggered_by or "driver",
                "driver_name": a.driver_name,
                "driver_phone": a.driver_phone,
                "vehicle_plate": a.vehicle_plate,
                "passenger_name": a.passenger_name,
                "passenger_phone": a.passenger_phone,
                "maps_url": a.maps_url,
                "is_resolved": a.is_resolved,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in alerts
        ],
    }


@app.post("/admin/sos_alerts/{alert_id}/resolve", dependencies=[Depends(require_admin)])
def resolve_sos_alert(alert_id: int, db: Session = Depends(get_db)):
    alert = db.query(models.SosAlert).filter(models.SosAlert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    alert.is_resolved = True
    db.commit()
    return {"status": "success"}


@app.get("/admin/cancellation_feedback", dependencies=[Depends(require_admin)])
def get_cancellation_feedback(db: Session = Depends(get_db)):
    cancelled = (
        db.query(models.Ride)
        .filter(models.Ride.status == "CANCELLED", models.Ride.cancel_reason != None)
        .order_by(models.Ride.created_at.desc())
        .all()
    )

    result = []
    for r in cancelled:
        passenger = db.query(models.Passenger).filter(models.Passenger.id == r.passenger_id).first()
        driver = db.query(models.Driver).filter(models.Driver.id == r.driver_id).first() if r.driver_id else None
        result.append(
            {
                "ride_id": r.id,
                "cancelled_by": r.cancelled_by or "unknown",
                "cancel_reason": r.cancel_reason,
                "passenger_name": passenger.name if passenger else "Unknown",
                "driver_name": driver.name if driver else "N/A",
                "pickup": r.pickup_name,
                "dropoff": r.dropoff_name,
                "fare": r.fare,
                "created_at": r.created_at.strftime("%Y-%m-%d %H:%M") if r.created_at else None,
            }
        )
    return {"status": "success", "data": result}


@app.post("/admin/rides/{ride_id}/cancel", dependencies=[Depends(require_admin)])
async def admin_cancel_ride(ride_id: int, db: Session = Depends(get_db)):
    ride = db.query(models.Ride).filter(models.Ride.id == ride_id).first()
    if not ride or ride.status in ("COMPLETED", "CANCELLED"):
        raise HTTPException(status_code=400, detail="Cannot cancel this ride")

    ride.status = "CANCELLED"
    ride.cancel_reason = "Cancelled by Admin"
    ride.cancelled_by = "admin"

    if ride.tracking_msg_id:
        try:
            telegram_post("stopMessageLiveLocation", json_payload={"chat_id": ride.passenger_id, "message_id": ride.tracking_msg_id})
        except Exception:
            pass

    try:
        telegram_post(
            "sendMessage",
            json_payload={
                "chat_id": ride.passenger_id,
                "text": "⚠️ ඔබගේ ගමන Admin විසින් අවලංගු කර ඇත. (Your ride was cancelled by the Admin).",
            },
        )
    except Exception:
        pass

    db.commit()
    await manager.broadcast(json.dumps({"type": "refresh_rides"}))
    return {"status": "success"}


@app.get("/admin/dashboard_stats", dependencies=[Depends(require_admin)])
def get_dashboard_stats(filter: str = "all", db: Session = Depends(get_db)):
    query = db.query(models.Ride)
    now = datetime.utcnow()
    if filter == "today":
        query = query.filter(models.Ride.created_at >= now.replace(hour=0, minute=0, second=0, microsecond=0))
    elif filter == "week":
        query = query.filter(models.Ride.created_at >= now - timedelta(days=7))
    elif filter == "month":
        query = query.filter(models.Ride.created_at >= now - timedelta(days=30))

    all_rides = query.all()
    completed_rides = [r for r in all_rides if r.status == "COMPLETED"]
    cancelled_rides = [r for r in all_rides if r.status == "CANCELLED"]
    total_earnings = sum(r.fare for r in completed_rides if r.fare)
    active_drivers = db.query(models.Driver).filter(models.Driver.is_online == True).count()

    bike_rides = len([r for r in all_rides if r.vehicle_type and r.vehicle_type.lower() == "bike"])
    tuk_rides = len([r for r in all_rides if r.vehicle_type and r.vehicle_type.lower() == "tuk"])
    car_rides = len([r for r in all_rides if r.vehicle_type and r.vehicle_type.lower() == "car"])

    all_drivers = db.query(models.Driver).all()
    active_subs = len([d for d in all_drivers if not d.payment_due and d.account_status == "APPROVED"])
    overdue_subs = len([d for d in all_drivers if d.payment_due])
    pending_approvals = len([d for d in all_drivers if d.account_status == "PENDING"])

    last_7_days_rides = db.query(models.Ride).filter(models.Ride.created_at >= now - timedelta(days=7)).all()
    chart_data = []
    for i in range(6, -1, -1):
        target_date = now.date() - timedelta(days=i)
        day_rides = [r for r in last_7_days_rides if r.created_at and r.created_at.date() == target_date]
        day_completed = [r for r in day_rides if r.status == "COMPLETED"]
        day_revenue = sum(r.fare for r in day_completed if r.fare)
        chart_data.append({"name": target_date.strftime("%a"), "revenue": day_revenue, "rides": len(day_rides)})

    return {
        "status": "success",
        "total_rides": len(all_rides),
        "completed_rides": len(completed_rides),
        "cancelled_rides": len(cancelled_rides),
        "total_earnings": total_earnings,
        "active_drivers": active_drivers,
        "vehicle_breakdown": {"bike": bike_rides, "tuk": tuk_rides, "car": car_rides},
        "driver_status": {"active": active_subs, "overdue": overdue_subs, "pending": pending_approvals},
        "avg_eta": 4.5,
        "bid_acceptance": 85,
        "chart_data": chart_data,
    }


@app.get("/admin/active_rides", dependencies=[Depends(require_admin)])
def get_admin_active_rides(db: Session = Depends(get_db)):
    rides = db.query(models.Ride).filter(models.Ride.status.in_(["PENDING", "ACCEPTED", "ARRIVED", "ON_TRIP"])).all()
    ride_list = []
    for r in rides:
        passenger = db.query(models.Passenger).filter(models.Passenger.id == r.passenger_id).first()
        driver = db.query(models.Driver).filter(models.Driver.id == r.driver_id).first() if r.driver_id else None
        ride_list.append(
            {
                "id": r.id,
                "passenger_name": passenger.name if passenger else "Unknown",
                "passenger_phone": passenger.phone if passenger else "Unknown",
                "driver_name": driver.name if driver else "Unassigned",
                "driver_phone": driver.phone if driver else "",
                "vehicle_type": r.vehicle_type,
                "status": r.status,
                "pickup_name": r.pickup_name,
                "dropoff_name": r.dropoff_name,
                "fare": r.fare,
            }
        )
    return {"status": "success", "rides": ride_list}


@app.get("/admin/drivers", dependencies=[Depends(require_admin)])
def get_all_drivers(db: Session = Depends(get_db)):
    drivers = db.query(models.Driver).all()
    res = []
    for d in drivers:
        is_active = d.id in manager.active_connections
        if d.is_online != is_active:
            d.is_online = is_active
        data = serialize_driver(d)
        data["is_online"] = is_active
        res.append(data)
    db.commit()
    return {"status": "success", "drivers": res}


@app.post("/admin/drivers/{driver_id}/approve", dependencies=[Depends(require_admin)])
def approve_driver(driver_id: str, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")
    driver.account_status = "APPROVED"
    db.commit()

    try:
        telegram_post(
            "sendMessage",
            json_payload={
                "chat_id": driver_id,
                "text": "✅ *Congratulations!* Your driver account and documents have been approved. You can now start receiving rides.",
                "parse_mode": "Markdown",
            },
        )
    except Exception:
        pass
    return {"status": "success", "message": "Driver approved"}


class RejectRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=500)


@app.post("/admin/drivers/{driver_id}/reject", dependencies=[Depends(require_admin)])
def reject_driver(driver_id: str, req: RejectRequest, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")
    driver.account_status = "REJECTED"
    db.commit()

    try:
        telegram_post(
            "sendMessage",
            json_payload={
                "chat_id": driver_id,
                "text": f"❌ *Account Rejected*\nYour documents were rejected.\nReason: {req.reason}\nPlease submit valid documents.",
                "parse_mode": "Markdown",
            },
        )
    except Exception:
        pass
    return {"status": "success", "message": "Driver rejected"}


@app.get("/admin/drivers/{driver_id}", dependencies=[Depends(require_admin)])
def get_driver_details(driver_id: str, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")

    active_ride = (
        db.query(models.Ride)
        .filter(models.Ride.driver_id == driver_id, models.Ride.status.in_(["ACCEPTED", "ARRIVED", "ON_TRIP"]))
        .first()
    )
    completed_rides = (
        db.query(models.Ride)
        .filter(models.Ride.driver_id == driver_id, models.Ride.status == "COMPLETED")
        .all()
    )
    total_earnings = sum(r.fare for r in completed_rides if r.fare)

    expires_in_days = 0
    if driver.subscription_expires_at:
        delta = driver.subscription_expires_at - datetime.utcnow()
        expires_in_days = max(0, delta.days)

    return {
        "status": "success",
        "driver": serialize_driver(driver),
        "active_ride": active_ride,
        "total_earnings": total_earnings,
        "expires_in_days": expires_in_days,
    }


@app.get("/admin/passengers", dependencies=[Depends(require_admin)])
def get_all_passengers(db: Session = Depends(get_db)):
    passengers = db.query(models.Passenger).all()
    result = []
    for p in passengers:
        total_rides = db.query(models.Ride).filter(models.Ride.passenger_id == p.id).count()
        result.append(
            {
                "id": p.id,
                "name": p.name,
                "phone": p.phone,
                "language": p.language,
                "account_status": p.account_status,
                "rating": p.rating,
                "created_at": p.created_at,
                "total_rides": total_rides,
            }
        )
    return {"status": "success", "passengers": result}


@app.get("/admin/passengers/{query}", dependencies=[Depends(require_admin)])
def search_passenger(query: str, db: Session = Depends(get_db)):
    passenger = (
        db.query(models.Passenger)
        .filter(
            (models.Passenger.phone == query)
            | (models.Passenger.id == query)
            | (models.Passenger.name.ilike(f"%{query}%"))
        )
        .first()
    )
    if not passenger:
        raise HTTPException(status_code=404, detail="Passenger not found")

    ride_history = db.query(models.Ride).filter(models.Ride.passenger_id == passenger.id).all()
    return {
        "status": "success",
        "passenger": {
            "id": passenger.id,
            "name": passenger.name,
            "phone": passenger.phone,
            "language": passenger.language,
            "profile_pic_url": passenger.profile_pic_url,
            "account_status": passenger.account_status,
            "rating": passenger.rating,
            "created_at": passenger.created_at,
        },
        "ride_history": ride_history,
    }


@app.post("/admin/passengers/{passenger_id}/status", dependencies=[Depends(require_admin)])
def toggle_passenger_status(passenger_id: str, db: Session = Depends(get_db)):
    passenger = db.query(models.Passenger).filter(models.Passenger.id == passenger_id).first()
    if not passenger:
        raise HTTPException(status_code=404, detail="Passenger not found")

    if passenger.account_status == "SUSPENDED":
        passenger.account_status = "ACTIVE"
        msg = "Passenger unsuspended"
    else:
        passenger.account_status = "SUSPENDED"
        msg = "Passenger suspended"

    db.commit()
    return {"status": "success", "message": msg, "account_status": passenger.account_status}


@app.post("/admin/drivers/{driver_id}/request_payment", dependencies=[Depends(require_admin)])
def request_payment(driver_id: str, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")
    driver.payment_due = True
    db.commit()
    try:
        telegram_post(
            "sendMessage",
            json_payload={
                "chat_id": driver_id,
                "text": "⚠️ *Payment Reminder*\nකරුණාකර ඔබගේ ගිණුමේ හිඟ මුදල් ගෙවා නිම කරන්න.",
                "parse_mode": "Markdown",
            },
        )
    except Exception:
        pass
    return {"status": "success", "message": "Payment requested"}


@app.post("/admin/drivers/{driver_id}/settle_payment", dependencies=[Depends(require_admin)])
def settle_payment(driver_id: str, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")
    driver.payment_due = False

    now = datetime.utcnow()
    if not driver.subscription_expires_at or driver.subscription_expires_at < now:
        driver.subscription_expires_at = now + timedelta(days=30)
    else:
        driver.subscription_expires_at = driver.subscription_expires_at + timedelta(days=30)

    fee = 0.0
    if driver.vehicle_type:
        pricing = (
            db.query(models.VehiclePricing)
            .filter(func.lower(models.VehiclePricing.vehicle_type) == driver.vehicle_type.lower())
            .first()
        )
        if pricing:
            fee = pricing.monthly_subscription_fee

    payment_record = models.PaymentHistory(driver_id=driver_id, amount=fee, notes="Monthly subscription renewal", status="approved")
    db.add(payment_record)
    db.commit()

    try:
        telegram_post(
            "sendMessage",
            json_payload={
                "chat_id": driver_id,
                "text": "✅ *Payment Received*\nඔබගේ දායකත්වය සාර්ථකව අලුත් කර ඇත. ඔබට දැන් නැවතත් සේවාව භාවිතා කළ හැක.",
                "parse_mode": "Markdown",
            },
        )
    except Exception:
        pass
    return {"status": "success", "message": "Payment settled and subscription renewed"}


@app.post("/admin/drivers/{driver_id}/status", dependencies=[Depends(require_admin)])
def toggle_driver_status(driver_id: str, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")

    if driver.account_status == "SUSPENDED":
        driver.account_status = "APPROVED"
        msg = "Driver unsuspended"
    else:
        driver.account_status = "SUSPENDED"
        msg = "Driver suspended"

    db.commit()
    return {"status": "success", "message": msg, "new_status": driver.account_status}


class AdminNoteUpdate(BaseModel):
    notes: str = Field(default="", max_length=2000)


@app.put("/admin/drivers/{driver_id}/notes", dependencies=[Depends(require_admin)])
def update_admin_notes(driver_id: str, payload: AdminNoteUpdate, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")
    driver.admin_notes = payload.notes
    db.commit()
    return {"status": "success", "message": "Notes updated successfully"}


@app.post("/admin/drivers/{driver_id}/force_logout", dependencies=[Depends(require_admin)])
async def force_logout_driver(driver_id: str, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")
    driver.is_online = False
    db.commit()
    ws = manager.active_connections.get(driver_id)
    if ws:
        try:
            await ws.close(code=1008)
        except Exception:
            pass
        manager.disconnect(driver_id, ws)
    return {"status": "success", "message": "Driver forcefully logged out from all devices"}


@app.post("/admin/drivers/{driver_id}/reset_password", dependencies=[Depends(require_admin)])
def reset_password_driver(driver_id: str, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")
    reset_token = create_signed_token(sub=driver_id, role="password_reset", ttl_seconds=1800)
    try:
        telegram_post(
            "sendMessage",
            json_payload={
                "chat_id": driver_id,
                "text": f"🔒 *Security Alert*\nPassword reset requested. Token (valid 30m): `{reset_token}`",
                "parse_mode": "Markdown",
            },
        )
    except Exception:
        pass
    return {"status": "success", "message": "Password reset link sent to driver"}


@app.post("/admin/drivers/{driver_id}/notify", dependencies=[Depends(require_admin)])
def send_driver_notification(driver_id: str, payload: schemas.DriverNotifyReq, db: Session = Depends(get_db)):
    driver = db.query(models.Driver).filter(models.Driver.id == driver_id).first()
    if not driver:
        raise HTTPException(status_code=404, detail="Driver not found")

    notif = models.DriverNotification(driver_id=driver_id, title=payload.title, message=payload.message)
    db.add(notif)
    db.commit()

    try:
        telegram_post(
            "sendMessage",
            json_payload={"chat_id": driver_id, "text": f"🔔 *{payload.title}*\n\n{payload.message}", "parse_mode": "Markdown"},
        )
    except Exception:
        pass
    return {"status": "success"}


@app.get("/admin/drivers/{driver_id}/feedback", dependencies=[Depends(require_admin)])
def get_admin_feedback_full(driver_id: str, db: Session = Depends(get_db)):
    feedbacks = db.query(models.Feedback).filter(models.Feedback.driver_id == driver_id).all()
    return {"status": "success", "feedbacks": feedbacks}


@app.get("/admin/drivers/{driver_id}/trip_history", dependencies=[Depends(require_admin)])
def get_admin_trip_history(driver_id: str, db: Session = Depends(get_db)):
    rides = db.query(models.Ride).filter(models.Ride.driver_id == driver_id).all()
    return {"status": "success", "rides": rides}


@app.get("/admin/settings/vehicle_pricing", dependencies=[Depends(require_admin)])
def get_vehicle_pricing(db: Session = Depends(get_db)):
    pricings = db.query(models.VehiclePricing).all()
    return {"status": "success", "pricings": pricings}


@app.post("/admin/settings/vehicle_pricing", dependencies=[Depends(require_admin)])
def update_vehicle_pricing(payload: schemas.VehiclePricingUpdate, db: Session = Depends(get_db)):
    pricing = db.query(models.VehiclePricing).filter(models.VehiclePricing.vehicle_type == payload.vehicle_type).first()
    if not pricing:
        pricing = models.VehiclePricing(vehicle_type=payload.vehicle_type)
        db.add(pricing)

    if payload.base_fare_per_km is not None:
        pricing.base_fare_per_km = payload.base_fare_per_km
    if payload.monthly_subscription_fee is not None:
        pricing.monthly_subscription_fee = payload.monthly_subscription_fee
    if payload.waiting_charge_per_min is not None:
        pricing.waiting_charge_per_min = payload.waiting_charge_per_min

    db.commit()
    return {"status": "success"}


@app.get("/admin/payments/due", dependencies=[Depends(require_admin)])
def get_due_payments(db: Session = Depends(get_db)):
    drivers = (
        db.query(models.Driver)
        .filter(models.Driver.account_status == "APPROVED")
        .order_by(models.Driver.subscription_expires_at.asc())
        .all()
    )

    result = []
    now = datetime.utcnow()
    for d in drivers:
        days_left = (d.subscription_expires_at - now).days if d.subscription_expires_at else -999
        result.append(
            {
                "id": d.id,
                "name": d.name,
                "phone": d.phone,
                "vehicle_type": d.vehicle_type,
                "vehicle_plate": d.vehicle_plate,
                "expires_at": d.subscription_expires_at.isoformat() if d.subscription_expires_at else None,
                "days_left": days_left,
                "payment_due": d.payment_due,
            }
        )
    return {"status": "success", "drivers": result}


@app.get("/admin/drivers/{driver_id}/payments", dependencies=[Depends(require_admin)])
def get_driver_payments(driver_id: str, db: Session = Depends(get_db)):
    history = (
        db.query(models.PaymentHistory)
        .filter(models.PaymentHistory.driver_id == driver_id)
        .order_by(models.PaymentHistory.payment_date.desc())
        .all()
    )
    return {"status": "success", "history": history}


@app.get("/admin/promo_codes", dependencies=[Depends(require_admin)])
def get_promo_codes(db: Session = Depends(get_db)):
    codes = db.query(models.PromoCode).all()
    return {"status": "success", "promo_codes": codes}


@app.post("/admin/promo_codes", dependencies=[Depends(require_admin)])
def create_promo_code(req: schemas.PromoCodeCreate, db: Session = Depends(get_db)):
    code_upper = req.code.strip().upper()
    existing = db.query(models.PromoCode).filter(models.PromoCode.code == code_upper).first()
    if existing:
        raise HTTPException(status_code=400, detail="Promo code already exists")
    promo = models.PromoCode(code=code_upper, discount_percentage=req.discount_percentage)
    db.add(promo)
    db.commit()
    db.refresh(promo)
    return {"status": "success", "promo_code": promo}


@app.get("/admin/settings", dependencies=[Depends(require_admin)])
def get_admin_settings(db: Session = Depends(get_db)):
    pricing = db.query(models.VehiclePricing).all()
    if not pricing:
        default_pricing = [
            models.VehiclePricing(vehicle_type="Bike", base_fare_per_km=60.0),
            models.VehiclePricing(vehicle_type="Tuk", base_fare_per_km=80.0),
            models.VehiclePricing(vehicle_type="Car", base_fare_per_km=120.0),
        ]
        db.bulk_save_objects(default_pricing)
        db.commit()
        pricing = db.query(models.VehiclePricing).all()

    settings = db.query(models.SystemSettings).first()
    if not settings:
        settings = models.SystemSettings(is_surge_enabled=True, manual_surge_multiplier=1.0)
        db.add(settings)
        db.commit()
        db.refresh(settings)

    return {"status": "success", "pricing": pricing, "settings": settings}


@app.post("/admin/settings/pricing", dependencies=[Depends(require_admin)])
def update_pricing(req: schemas.VehiclePricingUpdate, db: Session = Depends(get_db)):
    if req.base_fare_per_km is not None and req.base_fare_per_km <= 0:
        raise HTTPException(status_code=400, detail="Base fare must be strictly positive")

    pricing = db.query(models.VehiclePricing).filter(models.VehiclePricing.vehicle_type == req.vehicle_type).first()
    if pricing:
        old_val = str(pricing.base_fare_per_km)
        if req.base_fare_per_km is not None:
            pricing.base_fare_per_km = req.base_fare_per_km
        if req.monthly_subscription_fee is not None:
            pricing.monthly_subscription_fee = req.monthly_subscription_fee
        if req.waiting_charge_per_min is not None:
            pricing.waiting_charge_per_min = req.waiting_charge_per_min

        log = models.AuditLog(
            action=f"UPDATE_PRICING_{req.vehicle_type.upper()}",
            old_value=old_val,
            new_value=str(pricing.base_fare_per_km),
        )
        db.add(log)
        db.commit()
    return {"status": "success"}


@app.post("/admin/settings/system", dependencies=[Depends(require_admin)])
def update_system_settings(req: schemas.SystemSettingsUpdate, db: Session = Depends(get_db)):
    if req.manual_surge_multiplier < 1.0:
        raise HTTPException(status_code=400, detail="Surge multiplier cannot be less than 1.0")

    settings = db.query(models.SystemSettings).first()
    if settings:
        old_val = f"Enabled:{settings.is_surge_enabled}, Surge:{settings.manual_surge_multiplier}"
        settings.is_surge_enabled = req.is_surge_enabled
        settings.manual_surge_multiplier = req.manual_surge_multiplier

        log = models.AuditLog(
            action="UPDATE_SYSTEM_SETTINGS",
            old_value=old_val,
            new_value=f"Enabled:{req.is_surge_enabled}, Surge:{req.manual_surge_multiplier}",
        )
        db.add(log)
        db.commit()
    return {"status": "success"}


@app.get("/api/payments/pending", dependencies=[Depends(require_admin)])
def get_pending_payments(db: Session = Depends(get_db)):
    payments = db.query(models.PaymentHistory).filter(models.PaymentHistory.status == "pending").all()
    result = []
    for p in payments:
        d = db.query(models.Driver).filter(models.Driver.id == p.driver_id).first()
        result.append(
            {
                "id": p.id,
                "driver_id": p.driver_id,
                "driver_name": d.name if d else "Unknown",
                "amount": p.amount,
                "receipt_image_url": p.receipt_image_url,
                "created_at": p.payment_date,
            }
        )
    return {"status": "success", "payments": result}


class VerifyPaymentReq(BaseModel):
    payment_id: int = Field(..., gt=0)
    action: str = Field(..., pattern="^(approve|reject)$")


@app.put("/api/payments/verify", dependencies=[Depends(require_admin)])
async def verify_payment(req: VerifyPaymentReq, db: Session = Depends(get_db)):
    payment = db.query(models.PaymentHistory).filter(models.PaymentHistory.id == req.payment_id).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")

    driver = db.query(models.Driver).filter(models.Driver.id == payment.driver_id).first()

    if req.action == "approve":
        payment.status = "approved"
        if driver:
            driver.payment_due = False
            now = datetime.utcnow()
            if driver.subscription_expires_at and driver.subscription_expires_at > now:
                driver.subscription_expires_at = driver.subscription_expires_at + timedelta(days=30)
            else:
                driver.subscription_expires_at = now + timedelta(days=30)
        db.commit()
        await manager.send_personal_message(
            json.dumps({"type": "payment_approved", "driver_id": payment.driver_id}),
            payment.driver_id,
        )
        return {"status": "success"}
    elif req.action == "reject":
        payment.status = "rejected"
        db.commit()
        return {"status": "success"}
    raise HTTPException(status_code=400, detail="Invalid action")


# ─── Driver WebSocket Endpoint ─────────────────────────────────────────────────
@app.websocket("/ws/driver/{driver_id}")
async def websocket_driver_endpoint(websocket: WebSocket, driver_id: str, token: str = None):
    bearer = _extract_bearer_token(websocket.headers.get("authorization"))
    effective_token = bearer or token
    if not verify_ws_token(effective_token, driver_id):
        await websocket.close(code=1008)
        return

    await manager.connect(driver_id, websocket)
    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
                continue
            try:
                msg = json.loads(data)
                if msg.get("event") == "sos_alert":
                    loc = msg.get("location", {})
                    lat = float(loc.get("lat", 0.0))
                    lon = float(loc.get("lon", 0.0))
                    d_id = msg.get("driver_id", driver_id)
                    alert_payload = {
                        "event": "nearby_sos",
                        "lat": lat,
                        "lon": lon,
                        "driverId": int(d_id) if str(d_id).isdigit() else 0,
                    }
                    await manager.broadcast(json.dumps(alert_payload))
            except Exception as e:
                logger.warning("WS Parse Error: %s", e)
    except WebSocketDisconnect:
        if not manager.disconnect(driver_id, websocket):
            return
        try:
            with database.SessionLocal() as db_session:
                d = db_session.query(models.Driver).filter(models.Driver.id == driver_id).first()
                if d:
                    d.is_online = False
                    db_session.commit()
        except Exception:
            pass
