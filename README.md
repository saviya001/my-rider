# My Rider — Ride-Sharing Platform

Full-stack ride-hailing platform supporting **Bike**, **Tuk**, and **Car** bookings via Telegram, real-time driver dispatch and live location tracking, an administrative portal, and a Telegram Mini App map picker.

---

## Architecture

```text
Passenger (Telegram) ──► Telegram Bot (aiogram 3, bot.py) ──┐
Passenger Map Picker ──► Next.js Mini App (Vercel)          ├──► FastAPI Backend (main.py) ──► SQLite / PostgreSQL
Admin Operator       ──► React + Vite Admin Panel (Vercel) ─┤         │               │
Driver Mobile App    ──► Android App (REST + WebSocket) ────┘         ▼               ▼
                                                               Telegram Bot API   OSRM Routing API
```

### Repository Structure

| Path | Description |
| --- | --- |
| `ride_sharing_osrm/main.py` | FastAPI REST + WebSocket backend (`uvicorn main:app`) |
| `ride_sharing_osrm/bot.py` | Telegram passenger bot (`aiogram` FSM, Sinhala / English / Tamil) |
| `ride_sharing_osrm/models.py` | SQLAlchemy ORM models |
| `ride_sharing_osrm/schemas.py` | Pydantic request validation schemas |
| `ride_sharing_osrm/database.py` | Database engine & session setup (SQLite locally, PostgreSQL on Render) |
| `ride_sharing_osrm/test_hire_regressions.py` | Pytest regression & security test suite |
| `admin_panel/` | React 19 + Vite operations & analytics portal (protected by admin login) |
| `my-rides/vfi-rides-map/` | Next.js 16 + React Leaflet Telegram Mini App for map pin selection |
| `render.yaml` | Render Blueprint for unified Backend + Telegram Webhook Web Service |

---

## Local Setup

### 1. Clone & Configure Environment

```bash
cp .env.example .env
```

Edit `.env` and set at minimum:
- `SECRET_KEY` (`python -c "import secrets; print(secrets.token_hex(32))"`)
- `ADMIN_PASSWORD` and `ADMIN_API_KEY`
- `WS_AUTH_TOKEN`
- `TELEGRAM_BOT_TOKEN` (from `@BotFather`)

### 2. Backend & Telegram Bot (Python 3.11+)

```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate

pip install -r requirements.txt

# Terminal 1 — Start FastAPI backend:
cd ride_sharing_osrm
uvicorn main:app --host 0.0.0.0 --port 8000 --reload

# Terminal 2 — Start Telegram bot:
cd ride_sharing_osrm
python bot.py
```

### 3. Admin Web Panel (`admin_panel/`)

```bash
cd admin_panel
cp .env.example .env.local
npm install
npm run dev
```

Open `http://localhost:5173` and sign in with your `ADMIN_PASSWORD`.

### 4. Telegram Mini App (`my-rides/vfi-rides-map/`)

```bash
cd my-rides/vfi-rides-map
cp .env.example .env.local
npm install
npm run dev
```

### 5. Run Tests

```bash
pytest
```

---

## Production Deployment

### A. Backend & Telegram Bot on Render

You can deploy via the included `render.yaml` Blueprint or configure services manually:

1. **PostgreSQL Database (Recommended for Production)**
   - Create a Render PostgreSQL instance and copy its **Internal Database URL** for `DATABASE_URL`.

2. **FastAPI + Telegram Webhook Web Service (Single Service — No Separate Worker Required)**
   - **Root Directory:** `ride_sharing_osrm`
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/health`
   - **Environment Variables:**
     - `ENVIRONMENT=production`
     - `SECRET_KEY=<64-char-random-hex>`
     - `ADMIN_PASSWORD=<strong-password>`
     - `ADMIN_API_KEY=<strong-random-key>`
     - `WS_AUTH_TOKEN=<strong-random-token>`
     - `TELEGRAM_BOT_TOKEN=<new-botfather-token>`
     - `WEBHOOK_BASE_URL=https://<your-api-service>.onrender.com`
     - `TELEGRAM_WEBHOOK_SECRET=<random-webhook-secret>`
     - `BACKEND_URL=https://<your-api-service>.onrender.com`
     - `WEB_APP_URL=https://<your-mini-app>.vercel.app`
     - `ADMIN_TELEGRAM_CHAT_ID=<your-telegram-user-id>`
     - `DATABASE_URL=<render-postgres-url>`
     - `PUBLIC_BASE_URL=https://<your-api-service>.onrender.com`
     - `CORS_ORIGINS=https://<your-admin-panel>.vercel.app,https://<your-mini-app>.vercel.app`
     - `OSRM_BASE_URL=https://router.project-osrm.org`

   > **Note:** On startup, FastAPI automatically registers `POST /telegram/webhook` with Telegram and keeps the webhook registered across shutdowns so Render free-tier spin-downs wake up automatically when a passenger sends a Telegram message. Keep the Render Web Service at **1 instance** (`--workers 1`) while using the in-memory WebSocket `ConnectionManager` and `aiogram` FSM storage.

### B. Web Frontends on Vercel

1. **Admin Panel (`admin_panel/`)**
   - Import the GitHub repository into Vercel and set **Root Directory** to `admin_panel`.
   - Framework Preset: **Vite** (`npm run build`, output `dist`).
   - Environment Variables:
     - `VITE_API_BASE_URL=https://<your-api-service>.onrender.com`
     - `VITE_WS_BASE_URL=wss://<your-api-service>.onrender.com`
     - `VITE_MAPBOX_TOKEN=<optional-mapbox-public-token>`

2. **Telegram Mini App (`my-rides/vfi-rides-map/`)**
   - Import the repository into Vercel and set **Root Directory** to `my-rides/vfi-rides-map`.
   - Framework Preset: **Next.js**.
   - Environment Variables:
     - `NEXT_PUBLIC_API_BASE_URL=https://<your-api-service>.onrender.com`
     - `NEXT_PUBLIC_WS_BASE_URL=wss://<your-api-service>.onrender.com`
     - `NEXT_PUBLIC_GEOCODER_URL=https://photon.komoot.io`
     - `NEXT_PUBLIC_MAPBOX_TOKEN=<optional-mapbox-public-token>`
   - Set the deployed Vercel URL as `WEB_APP_URL` on the Render Bot service.
