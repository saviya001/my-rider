import asyncio
import os
import websockets

WS_BASE_URL = os.getenv("BACKEND_WS_URL", "ws://127.0.0.1:8000").rstrip("/")
WS_TOKEN = os.getenv("WS_AUTH_TOKEN", "")


async def run_check(driver_id: str = "1000"):
    async with websockets.connect(f"{WS_BASE_URL}/ws/driver/{driver_id}?token={WS_TOKEN}") as ws:
        print("Connected")


if __name__ == "__main__":
    asyncio.run(run_check())
