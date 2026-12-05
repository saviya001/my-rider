"""Isolated hire, security, and deployment readiness regressions."""
import asyncio
import importlib
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from fastapi import BackgroundTasks
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


@pytest.fixture
def backend(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).parent))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-hmac-signing-only")
    monkeypatch.setenv("ADMIN_PASSWORD", "test-admin-pass")
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-api-key")
    monkeypatch.setenv("WS_AUTH_TOKEN", "test-ws-shared-token")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "0000000000:TEST_PLACEHOLDER_TOKEN")
    monkeypatch.delenv("WEBHOOK_BASE_URL", raising=False)
    monkeypatch.delenv("TELEGRAM_WEBHOOK_SECRET", raising=False)
    monkeypatch.setenv("CORS_ORIGINS", "https://admin.example.com,https://map.example.com")

    database = importlib.import_module("database")
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    sessions = sessionmaker(bind=engine)
    monkeypatch.setattr(database, "engine", engine)
    monkeypatch.setattr(database, "SessionLocal", sessions)
    sys.modules.pop("main", None)
    api = importlib.import_module("main")
    post = Mock(
        return_value=Mock(
            status_code=200,
            json=lambda: {"ok": True, "result": {"message_id": 123}},
        )
    )
    monkeypatch.setattr(api.requests, "post", post)
    with sessions() as db:
        db.add(
            api.models.Driver(
                id="driver-test",
                name="Driver",
                is_online=True,
                current_lat=6.9,
                current_lon=79.9,
            )
        )
        db.add(api.models.Passenger(id="passenger-test", name="Passenger"))
        db.add(
            api.models.Ride(
                id=1,
                driver_id="driver-test",
                passenger_id="passenger-test",
                pickup_lat=6.8,
                pickup_lon=79.8,
                dropoff_lat=6.95,
                dropoff_lon=79.95,
                vehicle_type="bike",
                status="ACCEPTED",
                tracking_msg_id="123",
                actual_distance_km=0.0,
            )
        )
        db.add(
            api.models.VehiclePricing(
                vehicle_type="Bike",
                base_fare_per_km=60.0,
                waiting_charge_per_min=5.0,
            )
        )
        db.commit()
        yield api, db, post
    engine.dispose()
    sys.modules.pop("main", None)


@pytest.mark.parametrize("status", ["ACCEPTED", "ARRIVED", "ON_TRIP"])
def test_location_forwarded_during_active_hire(backend, status):
    api, db, post = backend
    ride = db.get(api.models.Ride, 1)
    ride.status = status
    db.commit()
    api.update_driver_location(
        api.schemas.DriverLocationUpdate(driver_id="driver-test", lat=6.91, lon=79.91),
        db,
    )
    payloads = [call.kwargs.get("json", {}) for call in post.call_args_list]
    assert any(
        p.get("message_id") == "123" and p.get("latitude") == 6.91 and p.get("longitude") == 79.91
        for p in payloads
    )
    assert db.get(api.models.Driver, "driver-test").current_lat == 6.91
    assert ride.actual_distance_km == 0.0


def test_on_trip_distance_tracking_is_preserved(backend):
    api, db, _ = backend
    ride = db.get(api.models.Ride, 1)
    ride.status = "ON_TRIP"
    ride.last_lat, ride.last_lon = 6.9, 79.9
    db.commit()
    expected_km = api.haversine(6.91, 79.91, 6.9, 79.9) / 1000.0
    api.update_driver_location(
        api.schemas.DriverLocationUpdate(driver_id="driver-test", lat=6.91, lon=79.91),
        db,
    )
    assert ride.actual_distance_km == pytest.approx(expected_km)
    assert (ride.last_lat, ride.last_lon) == (6.91, 79.91)


@pytest.mark.parametrize("status", ["COMPLETED", "CANCELLED"])
def test_location_not_shared_after_hire_ends(backend, status):
    api, db, post = backend
    db.get(api.models.Ride, 1).status = status
    db.commit()
    api.update_driver_location(
        api.schemas.DriverLocationUpdate(driver_id="driver-test", lat=6.91, lon=79.91),
        db,
    )
    post.assert_not_called()


def test_acceptance_creates_existing_live_location(backend):
    api, db, post = backend
    ride = db.get(api.models.Ride, 1)
    ride.status = "PENDING"
    ride.driver_id = None
    ride.tracking_msg_id = None
    db.commit()
    tasks = BackgroundTasks()
    result = asyncio.run(
        api.accept_ride(api.schemas.RideAccept(ride_id=1, driver_id="driver-test"), tasks, db)
    )
    assert result["status"] == "success"
    asyncio.run(tasks())
    db.expire_all()
    assert db.get(api.models.Ride, 1).tracking_msg_id == "123"
    assert any(c.kwargs.get("json", {}).get("live_period") == 3600 for c in post.call_args_list)


def test_old_socket_disconnect_keeps_replacement(backend):
    api, _, _ = backend
    old, current = AsyncMock(), AsyncMock()

    async def reconnect():
        await api.manager.connect("driver-test", old)
        await api.manager.connect("driver-test", current)
        assert api.manager.disconnect("driver-test", old) is False
        await api.manager.send_personal_message('{"type": "chat_message"}', "driver-test")

    asyncio.run(reconnect())
    current.send_text.assert_awaited_once_with('{"type": "chat_message"}')
    assert api.manager.disconnect("driver-test", current) is True


def test_passenger_messages_stored_and_delivered_after_reconnect(backend):
    api, db, _ = backend
    old, current = AsyncMock(), AsyncMock()

    async def exchange():
        await api.manager.connect("driver-test", old)
        await api.manager.connect("driver-test", current)
        api.manager.disconnect("driver-test", old)
        result = await api.add_passenger_message(
            api.schemas.ChatMessage(ride_id=1, text="I am at the entrance"), db
        )
        assert result["status"] == "success"

    asyncio.run(exchange())
    current.send_text.assert_awaited_once_with('{"type": "chat_message"}')
    active = api.get_active_ride("driver-test", db)
    assert json.loads(active["ride"]["chat_history"])[-1]["sender"] == "passenger"
    assert json.loads(active["ride"]["chat_history"])[-1]["text"] == "I am at the entrance"


def test_passenger_message_notification_queued_until_driver_reconnects(backend):
    api, db, _ = backend
    current = AsyncMock()

    async def exchange():
        await api.add_passenger_message(api.schemas.ChatMessage(ride_id=1, text="Hello"), db)
        assert "driver-test" in api.manager.offline_queue
        await api.manager.connect("driver-test", current)

    asyncio.run(exchange())
    current.send_text.assert_awaited_once_with('{"type": "chat_message"}')
    assert api.manager.offline_queue["driver-test"] == []


def test_failed_old_broadcast_keeps_replacement_socket(backend):
    api, _, _ = backend
    old, current = AsyncMock(), AsyncMock()

    async def replace_then_fail(message):
        await api.manager.connect("driver-test", current)
        raise RuntimeError("Old connection closed")

    old.send_text.side_effect = replace_then_fail

    async def reconnect():
        await api.manager.connect("driver-test", old)
        await api.manager.broadcast('{"type": "refresh_rides"}')
        await api.manager.send_personal_message('{"type": "chat_message"}', "driver-test")

    asyncio.run(reconnect())
    current.send_text.assert_awaited_once_with('{"type": "chat_message"}')


def test_driver_messages_still_reach_passenger(backend):
    api, db, post = backend
    result = asyncio.run(
        api.send_message_to_passenger(api.schemas.ChatMessage(ride_id=1, text="On my way"), db)
    )
    assert result["status"] == "success"
    payload = post.call_args.kwargs["json"]
    assert payload["chat_id"] == "passenger-test" and "On my way" in payload["text"]
    assert json.loads(db.get(api.models.Ride, 1).chat_history)[-1]["sender"] == "driver"


def test_end_hire_preserves_fare_and_defers_notifications(backend):
    api, db, post = backend
    ride = db.get(api.models.Ride, 1)
    ride.status = "ON_TRIP"
    db.commit()
    tasks = BackgroundTasks()
    result = api.end_ride(
        api.schemas.RideAction(
            ride_id=1,
            driver_id="driver-test",
            actual_distance_km=5.0,
            waiting_time_minutes=2.0,
        ),
        tasks,
        db,
    )
    assert result == {"status": "success", "final_fare": 310}
    assert ride.status == "COMPLETED"
    assert ride.actual_distance_km == 5.0 and ride.waiting_time_minutes == 2.0
    assert api.get_active_ride("driver-test", db)["status"] == "no_active_ride"
    post.assert_not_called()
    asyncio.run(tasks())
    payloads = [c.kwargs["json"] for c in post.call_args_list]
    assert payloads[0]["message_id"] == "123"
    assert "310" in payloads[1]["text"]
    assert len(payloads[1]["reply_markup"]["inline_keyboard"][0]) == 5


def test_failed_stop_tracking_does_not_block_receipt(backend):
    api, db, post = backend
    db.get(api.models.Ride, 1).status = "ON_TRIP"
    db.commit()
    post.side_effect = [api.requests.Timeout(), Mock(status_code=200)]
    tasks = BackgroundTasks()
    result = api.end_ride(api.schemas.RideAction(ride_id=1, driver_id="driver-test"), tasks, db)
    assert result["status"] == "success"
    asyncio.run(tasks())
    assert post.call_count == 2
    assert "reply_markup" in post.call_args.kwargs["json"]


def test_completion_http_response_precedes_telegram_delivery(backend):
    api, db, post = backend
    db.get(api.models.Ride, 1).status = "ON_TRIP"
    db.commit()
    api.app.dependency_overrides[api.get_db] = lambda: db
    response_sent = []

    async def observed_app(scope, receive, send):
        async def observe(message):
            if message["type"] == "http.response.body" and not message.get("more_body", False):
                response_sent.append(True)
            await send(message)

        await api.app(scope, receive, observe)

    def deliver(*args, **kwargs):
        assert response_sent, "Telegram delivery delayed the driver's HTTP response"
        return Mock(status_code=200)

    post.side_effect = deliver

    async def complete():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=observed_app),
            base_url="http://testserver",
        ) as client:
            response = await client.post(
                "/end_ride/",
                json={
                    "ride_id": 1,
                    "driver_id": "driver-test",
                    "actual_distance_km": 5.0,
                    "waiting_time_minutes": 2.0,
                },
            )
            assert response.status_code == 200
            assert response.json() == {"status": "success", "final_fare": 310}

    asyncio.run(complete())
    assert post.call_count == 2


# ─── Security & Deployment Readiness Tests ─────────────────────────────────────
def test_driver_passwords_are_bcrypt_hashed_and_redacted(backend):
    api, db, _ = backend
    reg = api.driver_register(
        api.schemas.DriverRegisterReq(
            phone="0771234567",
            password="StrongPassword123!",
            name="Kasun",
            birthday="1995-01-01",
            emergency_number="0779999999",
            nic_number="950010001V",
            license_issue_date="2020-01-01",
            license_expiry="2030-01-01",
            vehicle_type="Bike",
            vehicle_plate="WP-AB-1234",
        ),
        db,
    )
    driver_row = db.get(api.models.Driver, reg["driver_id"])
    assert driver_row.password != "StrongPassword123!"
    assert driver_row.password.startswith("$2b$")

    login_res = api.driver_login(
        api.schemas.DriverLoginReq(phone="0771234567", password="StrongPassword123!"),
        db,
    )
    assert login_res["status"] == "success"
    assert login_res["access_token"]
    assert api.verify_ws_token(login_res["access_token"], reg["driver_id"]) is True
    assert api.verify_ws_token(login_res["access_token"], "other-driver") is False
    assert "password" not in api.serialize_driver(driver_row)


def test_admin_routes_require_authentication_and_cors_is_explicit(backend):
    api, db, _ = backend
    api.app.dependency_overrides[api.get_db] = lambda: db

    async def check_admin_and_cors():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api.app),
            base_url="http://testserver",
        ) as client:
            unauth = await client.get("/admin/drivers")
            assert unauth.status_code == 401

            bad_login = await client.post("/admin/login", json={"password": "wrong"})
            assert bad_login.status_code == 401

            login = await client.post("/admin/login", json={"password": "test-admin-pass"})
            assert login.status_code == 200
            token = login.json()["access_token"]

            authed = await client.get("/admin/drivers", headers={"Authorization": f"Bearer {token}"})
            assert authed.status_code == 200
            assert all("password" not in d for d in authed.json()["drivers"])

            preflight = await client.options(
                "/admin/login",
                headers={
                    "Origin": "https://admin.example.com",
                    "Access-Control-Request-Method": "POST",
                },
            )
            assert preflight.headers.get("access-control-allow-origin") == "https://admin.example.com"

            disallowed = await client.options(
                "/admin/login",
                headers={
                    "Origin": "https://evil.example.com",
                    "Access-Control-Request-Method": "POST",
                },
            )
            assert disallowed.headers.get("access-control-allow-origin") is None

    asyncio.run(check_admin_and_cors())


def test_osrm_url_uses_env_and_defaults_to_https_public_osrm(backend, monkeypatch):
    api, _, _ = backend
    monkeypatch.delenv("OSRM_URL", raising=False)
    monkeypatch.delenv("OSRM_BASE_URL", raising=False)
    default_url = api.build_osrm_route_url(79.8612, 6.9271, 79.9696, 6.9061)
    assert default_url.startswith("https://router.project-osrm.org/route/v1/driving/")

    monkeypatch.setenv("OSRM_BASE_URL", "https://osrm.internal.example.com/")
    custom_url = api.build_osrm_route_url(79.8612, 6.9271, 79.9696, 6.9061)
    assert custom_url.startswith("https://osrm.internal.example.com/route/v1/driving/")


def test_pydantic_rejects_invalid_coordinates_and_ratings(backend):
    api, _, _ = backend
    with pytest.raises(ValidationError):
        api.schemas.DriverLocationUpdate(driver_id="driver-test", lat=195.0, lon=79.9)
    with pytest.raises(ValidationError):
        api.schemas.RateRideReq(ride_id=1, rating=9)


# ─── Telegram Webhook & Bot Integration Tests ──────────────────────────────────
def test_bot_module_import_and_close_http_session_are_safe(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parent))
    bot_mod = importlib.import_module("bot")

    assert bot_mod.dp is not None
    assert callable(bot_mod.cmd_start)
    assert callable(bot_mod.close_http_session)

    monkeypatch.setenv("BACKEND_URL", "https://my-rider-1g4b.onrender.com/")
    monkeypatch.setenv("WEB_APP_URL", "https://miniapp.example.com")
    assert bot_mod._resolve_backend_url() == "https://my-rider-1g4b.onrender.com"
    assert bot_mod._resolve_web_app_url() == "https://miniapp.example.com"

    monkeypatch.delenv("BACKEND_URL", raising=False)
    monkeypatch.setenv("WEBHOOK_BASE_URL", "https://webhook-fallback.onrender.com/")
    assert bot_mod._resolve_backend_url() == "https://webhook-fallback.onrender.com"

    async def exercise_session():
        session = await bot_mod.get_session()
        assert not session.closed
        await bot_mod.close_http_session()
        assert session.closed
        assert bot_mod._http_session is None

    asyncio.run(exercise_session())


def test_webhook_returns_503_when_missing_token_or_base_url(backend, monkeypatch):
    api, _, _ = backend
    sample_update = {
        "update_id": 1001,
        "message": {
            "message_id": 1,
            "date": 1700000000,
            "chat": {"id": 42, "type": "private"},
            "from": {"id": 42, "is_bot": False, "first_name": "Nimal"},
            "text": "/start",
        },
    }

    async def verify_unconfigured():
        # Missing WEBHOOK_BASE_URL
        monkeypatch.delenv("WEBHOOK_BASE_URL", raising=False)
        async with api.lifespan(api.app):
            assert api.app.state.telegram_bot is None
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=api.app),
                base_url="http://testserver",
            ) as client:
                resp = await client.post("/telegram/webhook", json=sample_update)
                assert resp.status_code == 503

        # Missing TELEGRAM_BOT_TOKEN
        monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
        monkeypatch.setenv("WEBHOOK_BASE_URL", "https://my-rider-1g4b.onrender.com")
        async with api.lifespan(api.app):
            assert api.app.state.telegram_bot is None
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=api.app),
                base_url="http://testserver",
            ) as client:
                resp = await client.post("/telegram/webhook", json=sample_update)
                assert resp.status_code == 503

    asyncio.run(verify_unconfigured())


def test_webhook_lifespan_sets_webhook_keeps_on_shutdown_and_closes_sessions(backend, monkeypatch):
    api, _, _ = backend
    bot_mod = importlib.import_module("bot")

    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11")
    monkeypatch.setenv("WEBHOOK_BASE_URL", "https://my-rider-1g4b.onrender.com/")
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "render-webhook-secret")

    set_webhook_mock = AsyncMock(return_value=True)
    delete_webhook_mock = AsyncMock(return_value=True)
    monkeypatch.setattr(api.TelegramBot, "set_webhook", set_webhook_mock)
    monkeypatch.setattr(api.TelegramBot, "delete_webhook", delete_webhook_mock)

    async def verify_lifecycle():
        http_session = await bot_mod.get_session()
        assert not http_session.closed

        async with api.lifespan(api.app):
            active_bot = api.app.state.telegram_bot
            assert active_bot is not None
            set_webhook_mock.assert_awaited_once_with(
                url="https://my-rider-1g4b.onrender.com/telegram/webhook",
                secret_token="render-webhook-secret",
                drop_pending_updates=False,
            )
            session_close_spy = AsyncMock(wraps=active_bot.session.close)
            monkeypatch.setattr(active_bot.session, "close", session_close_spy)

        delete_webhook_mock.assert_not_awaited()
        session_close_spy.assert_awaited_once()
        assert http_session.closed
        assert bot_mod._http_session is None
        assert api.app.state.telegram_bot is None

    asyncio.run(verify_lifecycle())


def test_webhook_endpoint_verifies_secret_and_feeds_aiogram_dispatcher(backend, monkeypatch):
    api, _, _ = backend
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11")
    monkeypatch.setenv("WEBHOOK_BASE_URL", "https://my-rider-1g4b.onrender.com")
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "expected-secret-123")

    monkeypatch.setattr(api.TelegramBot, "set_webhook", AsyncMock(return_value=True))
    feed_update_mock = AsyncMock(return_value=None)
    monkeypatch.setattr(api.telegram_dp, "feed_update", feed_update_mock)

    update_payload = {
        "update_id": 9001,
        "message": {
            "message_id": 77,
            "date": 1700000123,
            "chat": {"id": 555001, "type": "private"},
            "from": {"id": 555001, "is_bot": False, "first_name": "Savindu"},
            "text": "/start",
        },
    }

    async def verify_webhook_requests():
        async with api.lifespan(api.app):
            bot_instance = api.app.state.telegram_bot
            assert bot_instance is not None

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=api.app),
                base_url="http://testserver",
            ) as client:
                # 1. Missing secret header -> 403
                no_hdr = await client.post("/telegram/webhook", json=update_payload)
                assert no_hdr.status_code == 403
                feed_update_mock.assert_not_awaited()

                # 2. Mismatched secret header -> 403
                bad_hdr = await client.post(
                    "/telegram/webhook",
                    json=update_payload,
                    headers={"X-Telegram-Bot-Api-Secret-Token": "wrong-secret"},
                )
                assert bad_hdr.status_code == 403
                feed_update_mock.assert_not_awaited()

                # 3. Valid secret header -> 200 {"ok": True} & dp.feed_update(bot, update)
                ok_resp = await client.post(
                    "/telegram/webhook",
                    json=update_payload,
                    headers={"X-Telegram-Bot-Api-Secret-Token": "expected-secret-123"},
                )
                assert ok_resp.status_code == 200
                assert ok_resp.json() == {"ok": True}
                feed_update_mock.assert_awaited_once()
                fed_bot, fed_update = feed_update_mock.await_args.args
                assert fed_bot is bot_instance
                assert fed_update.update_id == 9001
                assert fed_update.message.text == "/start"
                assert fed_update.message.bot is bot_instance

    asyncio.run(verify_webhook_requests())
