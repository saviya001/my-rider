import asyncio
import hmac
import json
import os
from urllib.parse import quote

import aiohttp
from aiogram import Bot, Dispatcher, F, types
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)
from aiogram.types.web_app_info import WebAppInfo
from dotenv import load_dotenv

load_dotenv()

def _resolve_backend_url() -> str:
    raw = (
        os.getenv("BACKEND_URL", "").strip()
        or os.getenv("WEBHOOK_BASE_URL", "").strip()
        or os.getenv("PUBLIC_BASE_URL", "").strip()
        or os.getenv("RENDER_EXTERNAL_URL", "").strip()
    )
    if raw:
        return raw.rstrip("/")
    port = os.getenv("PORT", "8000").strip() or "8000"
    return f"http://127.0.0.1:{port}"


def _resolve_web_app_url() -> str:
    return os.getenv("WEB_APP_URL", "").strip() or "https://vfi-rides-map.vercel.app"


TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
BACKEND_URL = _resolve_backend_url()
WEB_APP_URL = _resolve_web_app_url()
GEOCODER_URL = (os.getenv("GEOCODER_URL", "").strip() or "https://photon.komoot.io").rstrip("/")
ADMIN_API_KEY = os.getenv("ADMIN_API_KEY", "").strip()
ADMIN_TELEGRAM_CHAT_ID = os.getenv("ADMIN_TELEGRAM_CHAT_ID", "").strip()

dp = Dispatcher()

# Persistent HTTP session for fast communication
_http_session: aiohttp.ClientSession | None = None


async def get_session() -> aiohttp.ClientSession:
    global _http_session
    if _http_session is None or _http_session.closed:
        _http_session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12))
    return _http_session


async def close_http_session() -> None:
    """Cleanly closes the shared aiohttp ClientSession if open."""
    global _http_session
    if _http_session is not None and not _http_session.closed:
        await _http_session.close()
    _http_session = None


# In-memory language cache per user_id ("si", "en", "ta")
USER_LANG: dict[str, str] = {}


async def get_user_lang(user_id: str, state: FSMContext = None) -> str:
    if state is not None:
        try:
            data = await state.get_data()
            if data.get("lang") in ("si", "en", "ta"):
                USER_LANG[str(user_id)] = data["lang"]
                return data["lang"]
        except Exception:
            pass
    uid = str(user_id)
    if uid in USER_LANG:
        return USER_LANG[uid]
    try:
        session = await get_session()
        async with session.get(f"{BACKEND_URL}/get_passenger/{uid}") as resp:
            if resp.status == 200:
                pdata = await resp.json()
                lang = pdata.get("passenger", {}).get("language")
                if lang in ("si", "en", "ta"):
                    USER_LANG[uid] = lang
                    return lang
    except Exception:
        pass
    return "si"


# ─── Admin Config ──────────────────────────────────────────────────────────────
ADMIN_CONFIG_FILE = "admin_config.json"


def load_admin_chat_id() -> str | None:
    if ADMIN_TELEGRAM_CHAT_ID:
        return ADMIN_TELEGRAM_CHAT_ID
    if os.path.exists(ADMIN_CONFIG_FILE):
        try:
            with open(ADMIN_CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return str(data.get("admin_chat_id", "")) or None
        except Exception:
            return None
    return None


def save_admin_chat_id(chat_id: str):
    with open(ADMIN_CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump({"admin_chat_id": chat_id}, f)


def is_authorized_admin(user_id: str, supplied_secret: str = "") -> bool:
    current_admin = load_admin_chat_id()
    if current_admin and hmac.compare_digest(str(user_id), str(current_admin)):
        return True
    if ADMIN_API_KEY and supplied_secret and hmac.compare_digest(supplied_secret.strip(), ADMIN_API_KEY):
        return True
    return False


class RideState(StatesGroup):
    waiting_for_contact = State()
    waiting_for_safety_number = State()
    waiting_for_pickup = State()
    waiting_for_dropoff = State()
    waiting_for_cancel_reason = State()
    waiting_for_feedback = State()
    waiting_for_promo = State()


TEXTS = {
    "welcome": {
        "si": "🚕 My Rider වෙත සාදරයෙන් පිළිගනිමු!\n\nඔබට ක්‍රම 3කට පිටත්වන ස්ථානය ලබා දිය හැක:\n1️⃣ පහත 🗺️ 'සිතියමෙන් තෝරන්න' බොත්තම එබීමෙන්.\n2️⃣ පහත 📍 'මගේ ස්ථානය යවන්න' බොත්තම එබීමෙන්.\n3️⃣ මෙතන නගරයේ නම ටයිප් කර යැවීමෙන් (උදා: මාලබේ).",
        "en": "🚕 Welcome to My Rider!\n\nYou can set your Pick-up location in 3 ways:\n1️⃣ Click the 🗺️ 'Open Map' button below.\n2️⃣ Click the 📍 'Send my Location' button below.\n3️⃣ Type the city name here (e.g., Malabe).",
        "ta": "🚕 My Rider க்கு வரவேற்கிறோம்!\n\nபிக்-அப் இடத்தை 3 வழிகளில் வழங்கலாம்:\n1️⃣ கீழே உள்ள 🗺️ 'வரைபடத்தைத் திற' பொத்தானை அழுத்தவும்.\n2️⃣ கீழே உள்ள 📍 'எனது இருப்பிடத்தை அனுப்பு' பொத்தானை அழுத்தவும்.\n3️⃣ நகரத்தின் பெயரை டைப் செய்யவும் (எ.கா: Malabe).",
    },
    "btn_map": {
        "si": "🗺️ සිතියමෙන් තෝරන්න",
        "en": "🗺️ Open Map",
        "ta": "🗺️ வரைபடத்தைத் திற",
    },
    "btn_loc": {
        "si": "📍 මගේ ස්ථානය යවන්න",
        "en": "📍 Send my Location",
        "ta": "📍 எனது இருப்பிடத்தை அனுப்பு",
    },
    "pickup_ok": {
        "si": "✅ පිටත්වන ස්ථානය තහවුරුයි: {name}\n\nදැන් යාමට අවශ්‍ය ස්ථානය ලබා දෙන්න. ඒ සඳහාත් ඉහත ක්‍රම 3ම භාවිතා කළ හැක.",
        "en": "✅ Pick-up confirmed: {name}\n\nNow, provide your Destination. You can use any of the 3 methods above.",
        "ta": "✅ பிக்-அப் உறுதிப்படுத்தப்பட்டது: {name}\n\nஇப்போது உங்கள் இலக்கை (Destination) வழங்கவும். மேலே உள்ள 3 வழிகளையும் பயன்படுத்தலாம்.",
    },
    "loc_not_found": {
        "si": "❌ කණගාටුයි, එම ස්ථානය සොයාගත නොහැක. කරුණාකර නැවත නිවැරදිව ටයිප් කරන්න, නැතහොත් සිතියම භාවිතා කරන්න.",
        "en": "❌ Sorry, we couldn't find that location. Please type it correctly or use the Map.",
        "ta": "❌ மன்னிக்கவும், அந்த இடத்தை கண்டுபிடிக்க முடியவில்லை. சரியாக தட்டச்சு செய்யவும் அல்லது வரைபடத்தை பயன்படுத்தவும்.",
    },
    "calc": {
        "si": "🔄 ගාස්තු ගණනය කරමින් පවතී...",
        "en": "🔄 Calculating fares...",
        "ta": "🔄 கட்டணங்களை கணக்கிடுகிறது...",
    },
    "options": {
        "si": "🚖 **ගමනේ විස්තර:**\n📍 දුර: කි.මී. {dist}\n⏱️ කාලය: විනාඩි {dur}\n\n**අනුමාන ගාස්තු:**\n(අවසාන ගාස්තුව ගමන් කරන සැබෑ දුර සහ ගතවන කාලය අනුව වෙනස් විය හැක)\n🛵 යතුරුපැදි (Bike): රු. {bike_fare}\n🛺 ත්‍රිරෝද රථ (Tuk): රු. {tuk_fare}\n🚘 මෝටර් රථ (Car): රු. {car_fare}\n\nකරුණාකර වාහනය තෝරන්න:",
        "en": "🚖 **Ride Details:**\n📍 Distance: {dist} km\n⏱️ Duration: {dur} mins\n\n**Estimated Fares:**\n(Final fare may change based on actual distance and waiting time)\n🛵 Bike: LKR {bike_fare}\n🛺 Tuk: LKR {tuk_fare}\n🚘 Car: LKR {car_fare}\n\nSelect your vehicle:",
        "ta": "🚖 **சவாரி விவரங்கள்:**\n📍 தூரம்: {dist} கி.மீ\n⏱️ நேரம்: {dur} நிமிடங்கள்\n\n**மதிப்பிடப்பட்ட கட்டணங்கள்:**\n(உண்மையான தூரம் மற்றும் நேரத்தின் அடிப்படையில் இறுதி கட்டணம் மாறுபடலாம்)\n🛵 பைக்: ரூ. {bike_fare}\n🛺 ஆட்டோ (Tuk): ரூ. {tuk_fare}\n🚘 கார்: ரூ. {car_fare}\n\nஉங்கள் வாகனத்தை தேர்ந்தெடுக்கவும்:",
    },
    "surge_warn": {
        "si": "\n⚠️ **අධික ඉල්ලුම/කාලගුණය හේතුවෙන් විශේෂ ගාස්තු ක්‍රියාත්මකයි ({surge}x)!**\n",
        "en": "\n⚠️ **Surge Pricing Active ({surge}x) due to high demand/weather!**\n",
        "ta": "\n⚠️ **அதிக தேவை/வானிலை காரணமாக கூடுதல் கட்டணம் ({surge}x) அமலில் உள்ளது!**\n",
    },
    "promo_applied": {
        "si": "\n🎉 **වට්ටම් කේතය සක්‍රීයයි! ({discount}% වට්ටමක්)**\n",
        "en": "\n🎉 **Promo Code Applied! ({discount}% OFF)**\n",
        "ta": "\n🎉 **சலுகை குறியீடு பயன்படுத்தப்பட்டது! ({discount}% தள்ளுபடி)**\n",
    },
    "veh_buttons": {
        "si": ("🛵 යතුරුපැදි", "🛺 ත්‍රිරෝද රථ", "🚘 මෝටර් රථ", "❌ අවලංගු කරන්න", "🎟️ වට්ටම් කේතය"),
        "en": ("🛵 Bike", "🛺 Tuk", "🚘 Car", "❌ Cancel", "🎟️ Add Promo"),
        "ta": ("🛵 பைக்", "🛺 ஆட்டோ", "🚘 கார்", "❌ ரத்து செய்", "🎟️ சலுகை குறியீடு"),
    },
}


def build_vehicle_kb(lang: str) -> InlineKeyboardMarkup:
    b_bike, b_tuk, b_car, b_cancel, b_promo = TEXTS["veh_buttons"].get(lang, TEXTS["veh_buttons"]["si"])
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=b_bike, callback_data="book_Bike"), InlineKeyboardButton(text=b_tuk, callback_data="book_Tuk")],
            [InlineKeyboardButton(text=b_car, callback_data="book_Car"), InlineKeyboardButton(text=b_cancel, callback_data="book_Cancel")],
            [InlineKeyboardButton(text=b_promo, callback_data="add_promo")],
        ]
    )


async def reverse_geocode(lat: float, lon: float) -> str:
    url = f"{GEOCODER_URL}/reverse?lon={lon}&lat={lat}"
    headers = {"User-Agent": "MyRiderBot/1.0"}
    try:
        session = await get_session()
        async with session.get(url, headers=headers) as response:
            if response.status == 200:
                data = await response.json()
                if data and data.get("features"):
                    props = data["features"][0]["properties"]
                    name = props.get("name") or props.get("street")
                    city = props.get("city", "")
                    if name and city and city not in name:
                        return f"{name}, {city}"
                    if name:
                        return name
                    if city:
                        return city
    except Exception:
        pass
    return "Pinned Location"


async def geocode_address(address_text: str):
    safe_address = quote(address_text)
    url = f"{GEOCODER_URL}/api/?q={safe_address}&lat=6.9271&lon=79.8612&limit=1"
    headers = {"User-Agent": "MyRiderBot/1.0"}
    try:
        session = await get_session()
        async with session.get(url, headers=headers) as response:
            if response.status == 200:
                data = await response.json()
                if data and data.get("features"):
                    feature = data["features"][0]
                    lon = float(feature["geometry"]["coordinates"][0])
                    lat = float(feature["geometry"]["coordinates"][1])
                    props = feature["properties"]
                    name = props.get("name") or props.get("street") or address_text
                    city = props.get("city", "")
                    if city and city not in name:
                        name = f"{name}, {city}"
                    return {"lat": lat, "lon": lon, "name": name}
    except Exception:
        pass
    return None


def is_start_command(text: str) -> bool:
    if not text:
        return False
    txt = text.lower().strip()
    return txt in ["start", "star", "පටන් ගන්න", "ස්ටාර්"] or text.startswith("/start")


def is_cancel_command(text: str) -> bool:
    if not text:
        return False
    txt = text.lower().strip()
    return txt in ["cancel", "කැන්සල්", "❌"]


@dp.message(lambda msg: is_start_command(msg.text))
async def cmd_start(message: types.Message, state: FSMContext):
    user_id = str(message.from_user.id)
    lang = await get_user_lang(user_id, state)

    try:
        session = await get_session()
        async with session.get(f"{BACKEND_URL}/get_passenger_ride/{user_id}") as resp:
            data = await resp.json()
            if data.get("status") == "success":
                ride_status = data.get("ride_status")
                if ride_status == "ON_TRIP":
                    msgs = {
                        "en": "⚠️ You are currently on a trip! Please finish it before booking a new ride.",
                        "ta": "⚠️ நீங்கள் தற்போது பயணத்தில் உள்ளீர்கள்! புதிய சவாரி முன்பதிவு செய்யும் முன் இதை முடிக்கவும்.",
                        "si": "⚠️ ඔබට දැනටමත් ගමන් කරමින් පවතින සක්‍රීය හයර් එකක් ඇත! එය අවසන් වනතුරු අලුත් හයර් එකක් දැමිය නොහැක.",
                    }
                    await message.answer(msgs.get(lang, msgs["si"]))
                    return
                msgs = {
                    "en": "⚠️ You already have an active ride! Please cancel it before booking a new one.\n💡 Send 'cancel' or '❌' to cancel.",
                    "ta": "⚠️ உங்களிடம் ஏற்கனவே செயலில் உள்ள சவாரி உள்ளது! புதியதை முன்பதிவு செய்யும் முன் அதை ரத்து செய்யவும்.\n💡 ரத்து செய்ய 'cancel' அல்லது '❌' அனுப்பவும்.",
                    "si": "⚠️ ඔබට දැනටමත් සක්‍රීය හයර් එකක් ඇත! අලුත් එකක් දැමීමට පෙර එය අවලංගු කරන්න.\n💡 අවලංගු කිරීමට 'cancel' හෝ '❌' යවන්න.",
                }
                await message.answer(msgs.get(lang, msgs["si"]))
                return
    except Exception as e:
        print("Active ride check error:", e)

    await state.clear()
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="සිංහල 🇱🇰", callback_data="lang_si")],
            [InlineKeyboardButton(text="English 🇬🇧", callback_data="lang_en")],
            [InlineKeyboardButton(text="தமிழ் 🇱🇰", callback_data="lang_ta")],
        ]
    )
    await message.answer(
        "👋 My Rider වෙත සාදරයෙන් පිළිගනිමු!\nකරුණාකර ඔබේ භාෂාව තෝරන්න / Select your language / மொழியைத் தேர்ந்தெடுக்கவும்:",
        reply_markup=kb,
    )


@dp.callback_query(F.data.startswith("lang_"))
async def set_language(call: CallbackQuery, state: FSMContext):
    lang = call.data.split("_")[1]
    user_id = str(call.from_user.id)
    USER_LANG[user_id] = lang
    await state.update_data(lang=lang)
    try:
        await call.message.delete()
    except Exception:
        pass

    if lang == "si":
        btn_text = "📱 දුරකථන අංකය ලබා දෙන්න"
        text = "කරුණාකර පහත බොත්තම ඔබා ඔබගේ දුරකථන අංකය ලබා දෙන්න:"
    elif lang == "ta":
        btn_text = "📱 தொலைபேசி எண்ணைப் பகிரவும்"
        text = "தயவுசெய்து உங்கள் தொலைபேசி எண்ணை வழங்க கீழே உள்ள பொத்தானை அழுத்தவும்:"
    else:
        btn_text = "📱 Share Phone Number"
        text = "Please press the button below to share your phone number:"

    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=btn_text, request_location=False, request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await call.message.answer(text, reply_markup=kb)
    await state.set_state(RideState.waiting_for_contact)


async def _check_profile_pic_bg(bot_instance: Bot, user_id: int, state: FSMContext):
    try:
        photos = await bot_instance.get_user_profile_photos(user_id, limit=1)
        if photos.total_count > 0:
            # Store token-free proxy URL instead of raw api.telegram.org/file/bot<TOKEN> URL
            await state.update_data(profile_pic_url=f"{BACKEND_URL}/passenger_photo/{user_id}")
    except Exception as e:
        print("Failed to check profile photo:", e)


@dp.message(RideState.waiting_for_contact, F.contact)
async def handle_contact(message: types.Message, state: FSMContext):
    contact = message.contact
    phone = contact.phone_number
    name = message.from_user.first_name
    user_id = str(message.from_user.id)

    data = await state.get_data()
    lang = data.get("lang") or USER_LANG.get(user_id, "si")
    USER_LANG[user_id] = lang

    await state.update_data(phone=phone, name=name, user_id=user_id)

    prompts = {
        "en": "Please provide an emergency contact number (Safety Number):",
        "ta": "அவசர தொடர்புக்கு வேறு ஒரு தொலைபேசி எண்ணை வழங்கவும்:",
        "si": "හදිසි අවස්ථාවකදී සම්බන්ධ කරගත හැකි වෙනත් දුරකථන අංකයක් ලබා දෙන්න:",
    }
    await message.answer(prompts.get(lang, prompts["si"]), reply_markup=ReplyKeyboardRemove())
    await state.set_state(RideState.waiting_for_safety_number)
    asyncio.create_task(_check_profile_pic_bg(message.bot, message.from_user.id, state))


@dp.message(RideState.waiting_for_safety_number)
async def handle_safety_number(message: types.Message, state: FSMContext):
    safety_number = message.text
    data = await state.get_data()
    user_id = data.get("user_id", str(message.from_user.id))
    lang = data.get("lang") or USER_LANG.get(user_id, "si")
    USER_LANG[user_id] = lang
    name = data.get("name", message.from_user.first_name or "")

    payload = {
        "id": user_id,
        "name": name,
        "phone": data.get("phone", ""),
        "safety_number": safety_number,
        "language": lang,
        "profile_pic_url": data.get("profile_pic_url"),
    }

    try:
        session = await get_session()
        await session.post(f"{BACKEND_URL}/register_passenger/", json=payload)
    except Exception:
        pass

    if lang not in TEXTS["btn_map"]:
        lang = "si"

    kb = [
        [KeyboardButton(text=TEXTS["btn_map"][lang], web_app=WebAppInfo(url=WEB_APP_URL))],
        [KeyboardButton(text=TEXTS["btn_loc"][lang], request_location=True)],
    ]
    keyboard = ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

    prefixes = {"en": f"✅ Success {name}!", "ta": f"✅ வெற்றி {name}!", "si": f"✅ සාර්ථකයි {name}!"}
    msg = f"{prefixes.get(lang, prefixes['si'])}\n\n{TEXTS['welcome'][lang]}"
    await message.answer(msg, reply_markup=keyboard)
    await state.set_state(RideState.waiting_for_pickup)


async def forward_if_active_ride(message: types.Message, state: FSMContext = None) -> bool:
    if not message.text or is_start_command(message.text) or is_cancel_command(message.text) or message.text.startswith("/"):
        return False
    user_id = str(message.from_user.id)
    try:
        session = await get_session()
        async with session.get(f"{BACKEND_URL}/get_passenger_ride/{user_id}") as resp:
            data = await resp.json()
            if data.get("status") == "success":
                ride_id = data.get("ride_id")
                ride_status = data.get("ride_status")
                if ride_status in ("ACCEPTED", "ARRIVED", "ON_TRIP"):
                    lang = await get_user_lang(user_id, state)
                    if state is not None:
                        await state.clear()
                    await session.post(f"{BACKEND_URL}/add_passenger_message/", json={"ride_id": ride_id, "text": message.text})
                    sent_ack = {
                        "si": "💬 (පණිවිඩය රියදුරු වෙත යවන ලදී)",
                        "en": "💬 (Message sent to driver)",
                        "ta": "💬 (செய்தி ஓட்டுநருக்கு அனுப்பப்பட்டது)",
                    }
                    await message.answer(sent_ack.get(lang, sent_ack["si"]))
                    return True
    except Exception as e:
        print("Chat Forward Error:", e)
    return False


@dp.message(RideState.waiting_for_pickup)
async def handle_pickup(message: types.Message, state: FSMContext):
    if message.text and await forward_if_active_ride(message, state):
        return
    data = await state.get_data()
    lang = data.get("lang") or USER_LANG.get(str(message.from_user.id), "si")

    if message.web_app_data:
        loc_data = json.loads(message.web_app_data.data)
        lat, lon = loc_data["lat"], loc_data["lng"]
        loc_name = await reverse_geocode(lat, lon)
    elif message.location:
        lat, lon = message.location.latitude, message.location.longitude
        loc_name = await reverse_geocode(lat, lon)
    elif message.text:
        geo_data = await geocode_address(message.text)
        if not geo_data:
            return await message.answer(TEXTS["loc_not_found"][lang])
        lat, lon, loc_name = geo_data["lat"], geo_data["lon"], geo_data["name"]
    else:
        return

    await state.update_data(start_lat=lat, start_lon=lon, start_name=loc_name)
    msg_text = TEXTS["pickup_ok"][lang].format(name=loc_name)

    kb = [
        [KeyboardButton(text=TEXTS["btn_map"][lang], web_app=WebAppInfo(url=WEB_APP_URL))],
        [KeyboardButton(text=TEXTS["btn_loc"][lang], request_location=True)],
    ]
    await message.answer(msg_text, reply_markup=ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True))
    await state.set_state(RideState.waiting_for_dropoff)


@dp.message(RideState.waiting_for_dropoff)
async def handle_dropoff(message: types.Message, state: FSMContext):
    if message.text and await forward_if_active_ride(message, state):
        return
    data = await state.get_data()
    lang = data.get("lang") or USER_LANG.get(str(message.from_user.id), "si")

    if message.web_app_data:
        loc_data = json.loads(message.web_app_data.data)
        end_lat, end_lon = loc_data["lat"], loc_data["lng"]
        end_name = await reverse_geocode(end_lat, end_lon)
    elif message.location:
        end_lat, end_lon = message.location.latitude, message.location.longitude
        end_name = await reverse_geocode(end_lat, end_lon)
    elif message.text:
        geo_data = await geocode_address(message.text)
        if not geo_data:
            return await message.answer(TEXTS["loc_not_found"][lang])
        end_lat, end_lon, end_name = geo_data["lat"], geo_data["lon"], geo_data["name"]
    else:
        return

    wait_msg = await message.answer(TEXTS["calc"][lang], reply_markup=ReplyKeyboardRemove())
    start_lat, start_lon = data["start_lat"], data["start_lon"]
    promo_code = data.get("promo_code")
    session = await get_session()

    async def get_fare(v_type: str):
        url = f"{BACKEND_URL}/calculate_fare/?start_lat={start_lat}&start_lon={start_lon}&end_lat={end_lat}&end_lon={end_lon}&vehicle_type={v_type}"
        if promo_code:
            url += f"&promo_code={quote(str(promo_code))}"
        async with session.get(url) as response:
            if response.status == 200:
                return await response.json()
        return None

    results = await asyncio.gather(get_fare("bike"), get_fare("tuk"), get_fare("car"))
    try:
        await wait_msg.delete()
    except Exception:
        pass

    if all(results):
        dist = results[0]["route_details"]["distance_km"]
        dur = results[0]["route_details"]["duration_minutes"]
        surge = results[0].get("surge_multiplier", 1.0)
        surge_warn = TEXTS["surge_warn"][lang].format(surge=surge) if surge > 1.0 else ""
        discount = results[0].get("discount_applied", 0.0)
        discount_msg = TEXTS["promo_applied"][lang].format(discount=discount) if discount > 0 else ""

        text = surge_warn + discount_msg + TEXTS["options"][lang].format(
            dist=dist,
            dur=dur,
            bike_fare=results[0]["estimated_fare_lkr"],
            tuk_fare=results[1]["estimated_fare_lkr"],
            car_fare=results[2]["estimated_fare_lkr"],
        )
        await message.answer(text, reply_markup=build_vehicle_kb(lang), parse_mode="Markdown")
        await state.update_data(end_lat=end_lat, end_lon=end_lon, end_name=end_name)
    else:
        err_texts = {
            "si": "❌ ගාස්තු ගණනය කිරීමේ දෝෂයකි. කරුණාකර නැවත උත්සාහ කරන්න.",
            "en": "❌ Error calculating fare. Please try again.",
            "ta": "❌ கட்டணத்தை கணக்கிடுவதில் பிழை. மீண்டும் முயற்சிக்கவும்.",
        }
        await message.answer(err_texts.get(lang, err_texts["si"]))
        await state.clear()


@dp.callback_query(F.data == "add_promo")
async def handle_add_promo(call: CallbackQuery, state: FSMContext):
    lang = await get_user_lang(str(call.from_user.id), state)
    prompts = {
        "si": "🎟️ කරුණාකර ඔබගේ වට්ටම් කේතය (Promo Code) ටයිප් කර එවන්න:",
        "en": "🎟️ Please type and send your Promo Code:",
        "ta": "🎟️ தயவுசெய்து உங்கள் சலுகை குறியீட்டை (Promo Code) டைப் செய்து அனுப்பவும்:",
    }
    await call.message.edit_text(prompts.get(lang, prompts["si"]))
    await state.set_state(RideState.waiting_for_promo)


@dp.message(RideState.waiting_for_promo)
async def process_promo(message: types.Message, state: FSMContext):
    if message.text and await forward_if_active_ride(message, state):
        return
    promo_code = (message.text or "").strip().upper()
    state_data = await state.get_data()
    lang = state_data.get("lang") or USER_LANG.get(str(message.from_user.id), "si")

    session = await get_session()
    async with session.get(f"{BACKEND_URL}/validate_promo/?code={quote(promo_code)}") as response:
        data = await response.json()
        if data.get("status") == "success":
            discount = data["discount_percentage"]
            ok_msgs = {
                "si": f"✅ '{promo_code}' වට්ටම් කේතය පිළිගත්තා! ({discount}% වට්ටමක්)\n\n🔄 ගාස්තු නැවත ගණනය කරමින් පවතී...",
                "en": f"✅ Promo Code '{promo_code}' accepted! ({discount}% OFF)\n\n🔄 Recalculating fares...",
                "ta": f"✅ '{promo_code}' சலுகை குறியீடு ஏற்கப்பட்டது! ({discount}% தள்ளுபடி)\n\n🔄 கட்டணங்கள் மீண்டும் கணக்கிடப்படுகின்றன...",
            }
            await message.answer(ok_msgs.get(lang, ok_msgs["si"]))
            await state.update_data(promo_code=promo_code)

            start_lat, start_lon = state_data["start_lat"], state_data["start_lon"]
            end_lat, end_lon = state_data["end_lat"], state_data["end_lon"]

            async def get_fare(v_type: str):
                f_url = f"{BACKEND_URL}/calculate_fare/?start_lat={start_lat}&start_lon={start_lon}&end_lat={end_lat}&end_lon={end_lon}&vehicle_type={v_type}&promo_code={quote(promo_code)}"
                async with session.get(f_url) as res:
                    if res.status == 200:
                        return await res.json()
                return None

            results = await asyncio.gather(get_fare("bike"), get_fare("tuk"), get_fare("car"))
            if all(results):
                dist = results[0]["route_details"]["distance_km"]
                dur = results[0]["route_details"]["duration_minutes"]
                surge = results[0].get("surge_multiplier", 1.0)
                surge_warn = TEXTS["surge_warn"][lang].format(surge=surge) if surge > 1.0 else ""
                discount_msg = TEXTS["promo_applied"][lang].format(discount=discount)
                text = surge_warn + discount_msg + TEXTS["options"][lang].format(
                    dist=dist,
                    dur=dur,
                    bike_fare=results[0]["estimated_fare_lkr"],
                    tuk_fare=results[1]["estimated_fare_lkr"],
                    car_fare=results[2]["estimated_fare_lkr"],
                )
                await message.answer(text, reply_markup=build_vehicle_kb(lang), parse_mode="Markdown")
        else:
            inv_msgs = {
                "si": "❌ වලංගු නොවන වට්ටම් කේතයකි. කරුණාකර නැවත උත්සාහ කරන්න.",
                "en": "❌ Invalid Promo Code. Please try again.",
                "ta": "❌ தவறான சலுகை குறியீடு. மீண்டும் முயற்சிக்கவும்.",
            }
            await message.answer(inv_msgs.get(lang, inv_msgs["si"]))


@dp.callback_query(F.data.startswith("book_"))
async def handle_booking(call: CallbackQuery, state: FSMContext):
    action = call.data.split("_")[1]
    user_id = str(call.from_user.id)
    data = await state.get_data()
    lang = data.get("lang") or USER_LANG.get(user_id, "si")
    USER_LANG[user_id] = lang

    if action == "Cancel":
        cancel_msgs = {"si": "🚫 ගමන අවලංගු කරන ලදී.", "en": "🚫 Ride cancelled.", "ta": "🚫 சவாரி ரத்து செய்யப்பட்டது."}
        await call.message.edit_text(cancel_msgs.get(lang, cancel_msgs["si"]))
        await state.clear()
        return

    start_lat = data.get("start_lat")
    start_lon = data.get("start_lon")
    start_name = data.get("start_name", "Pinned Location")
    end_lat = data.get("end_lat")
    end_lon = data.get("end_lon")
    end_name = data.get("end_name", "Pinned Location")
    promo_code = data.get("promo_code")

    if not all([start_lat, start_lon, end_lat, end_lon]):
        exp_msgs = {
            "si": "❌ කාලය අවසන් වී ඇත. කරුණාකර නැවත Start එවන්න.",
            "en": "❌ Session expired. Please send Start again.",
            "ta": "❌ அமர்வு காலாவதியானது. மீண்டும் Start அனுப்பவும்.",
        }
        await call.message.edit_text(exp_msgs.get(lang, exp_msgs["si"]))
        return

    search_msgs = {
        "si": "⏳ ඔබගේ රියදුරා සොයමින් පවතී...",
        "en": f"⏳ Searching for your {action} driver...",
        "ta": "⏳ உங்கள் ஓட்டுநரைத் தேடுகிறது...",
    }
    await call.message.edit_text(search_msgs.get(lang, search_msgs["si"]))

    payload = {
        "passenger_id": user_id,
        "pickup_lat": start_lat,
        "pickup_lon": start_lon,
        "pickup_name": start_name,
        "dropoff_lat": end_lat,
        "dropoff_lon": end_lon,
        "dropoff_name": end_name,
        "vehicle_type": action.lower(),
    }
    if promo_code:
        payload["promo_code"] = promo_code

    session = await get_session()
    async with session.post(f"{BACKEND_URL}/request_ride/", json=payload) as response:
        if response.status == 200:
            resp_data = await response.json()
            ride_id = resp_data["ride_id"]
            fare = resp_data["details"]["estimated_fare_lkr"]
            dist = resp_data["details"]["route_details"]["distance_km"]

            if lang == "en":
                capacity = "1 Passenger" if action.lower() == "bike" else ("2 / 3 Passengers" if action.lower() == "tuk" else "3 / 4 Passengers")
                success_msg = (
                    f"✅ **Ride Requested Successfully!**\n\n"
                    f"🆔 Ride ID: `#{ride_id}`\n"
                    f"🚖 Vehicle: {action}\n"
                    f"👥 Capacity: {capacity}\n"
                    f"📍 Distance: {dist} km\n"
                    f"💵 Est. Fare: LKR {fare}\n\n"
                    f"🔍 *Please wait while we connect you with a driver...*\n\n"
                    f"💡 *To cancel the ride, type 'cancel' or '❌'.*"
                )
            elif lang == "ta":
                capacity = "1 பயணி" if action.lower() == "bike" else ("2 / 3 பயணிகள்" if action.lower() == "tuk" else "3 / 4 பயணிகள்")
                success_msg = (
                    f"✅ **சவாரி கோரிக்கை வெற்றிகரமாக அனுப்பப்பட்டது!**\n\n"
                    f"🆔 சவாரி எண்: `#{ride_id}`\n"
                    f"🚖 வாகனம்: {action}\n"
                    f"👥 பயணிகள்: {capacity}\n"
                    f"📍 தூரம்: {dist} கி.மீ\n"
                    f"💵 உத்தேச கட்டணம்: ரூ. {fare}\n\n"
                    f"🔍 *ஓட்டுநர் இணையும் வரை தயவுசெய்து காத்திருக்கவும்...*\n\n"
                    f"💡 *சவாரியை ரத்து செய்ய 'cancel' அல்லது '❌' என டைப் செய்யவும்.*"
                )
            else:
                capacity = "මගීන් 1" if action.lower() == "bike" else ("මගීන් 2 / 3" if action.lower() == "tuk" else "මගීන් 3 / 4")
                success_msg = (
                    f"✅ **ගමන් ඉල්ලීම සාර්ථකව යොමු කරන ලදී!**\n\n"
                    f"🆔 ගමන් අංකය: `#{ride_id}`\n"
                    f"🚖 වාහනය: {action}\n"
                    f"👥 මගීන් ගණන: {capacity}\n"
                    f"📍 දුර: කි.මී. {dist}\n"
                    f"💵 අනුමාන ගාස්තුව: රු. {fare}\n\n"
                    f"🔍 *දැන් රියදුරෙකු සම්බන්ධ වන තෙක් රැඳී සිටින්න...*\n\n"
                    f"💡 *ගමන අවලංගු කිරීමට අවශ්‍ය නම් 'cancel' හෝ '❌' ලෙස ටයිප් කර එවන්න.*"
                )
            await call.message.edit_text(success_msg, parse_mode="Markdown")
            asyncio.create_task(check_ride_timeout(call.message, ride_id, call.bot, lang=lang))
        else:
            err_msgs = {
                "si": "❌ දෝෂයකි. ගමන් ඉල්ලීම යොමු කළ නොහැක.",
                "en": "❌ Error requesting ride. Please try again.",
                "ta": "❌ சவாரி கோருவதில் பிழை. மீண்டும் முயற்சிக்கவும்.",
            }
            await call.message.edit_text(err_msgs.get(lang, err_msgs["si"]))

    await state.clear()


@dp.callback_query(F.data.startswith("bid_"))
async def handle_bid_action(call: CallbackQuery):
    parts = call.data.split("_")
    action = parts[1].upper()
    bid_id = int(parts[2])
    lang = await get_user_lang(str(call.from_user.id))

    session = await get_session()
    async with session.post(f"{BACKEND_URL}/resolve_bid/", json={"bid_id": bid_id, "action": action}) as response:
        if response.status == 200:
            data = await response.json()
            if data.get("status") == "success":
                if action == "ACCEPT":
                    acc_msgs = {
                        "si": "✅ ඔබ ලංසුව පිළිගත්තා! රියදුරා සම්බන්ධ කරමින් පවතී...",
                        "en": "✅ Bid accepted! Connecting you with the driver...",
                        "ta": "✅ ஏலம் ஏற்கப்பட்டது! ஓட்டுநருடன் இணைக்கிறது...",
                    }
                    await call.message.edit_text(acc_msgs.get(lang, acc_msgs["si"]))
                    await session.post(f"{BACKEND_URL}/accept_ride/", json={"ride_id": data["ride_id"], "driver_id": data["driver_id"]})
                else:
                    rej_msgs = {
                        "si": "❌ ඔබ ලංසුව ප්‍රතික්ෂේප කළා. වෙනත් රියදුරෙකු සම්බන්ධ වන තෙක් රැඳී සිටින්න.",
                        "en": "❌ Bid rejected. Waiting for another driver...",
                        "ta": "❌ ஏலம் நிராகரிக்கப்பட்டது. மற்றொரு ஓட்டுநருக்காக காத்திருக்கிறது...",
                    }
                    await call.message.edit_text(rej_msgs.get(lang, rej_msgs["si"]))
            else:
                await call.message.edit_text("⚠️ " + data.get("message", "Error"))
        else:
            await call.message.edit_text("❌ Server Error.")


@dp.message(lambda msg: is_cancel_command(msg.text))
async def handle_cancel_cmd(message: types.Message, state: FSMContext):
    user_id = str(message.from_user.id)
    lang = await get_user_lang(user_id, state)
    try:
        session = await get_session()
        async with session.get(f"{BACKEND_URL}/get_passenger_ride/{user_id}") as resp:
            data = await resp.json()
            if data.get("status") == "success":
                ride_id = data["ride_id"]
                ride_status = data.get("ride_status")
                actual_distance = data.get("actual_distance_km", 0.0)
                if ride_status == "ON_TRIP" or actual_distance > 1.0:
                    cannot_msgs = {
                        "si": "⚠️ රියදුරා ගමන ආරම්භ කර ඇති බැවින් අවලංගු කළ නොහැක.",
                        "en": "⚠️ Cannot cancel as the driver has already started the trip.",
                        "ta": "⚠️ ஓட்டுநர் பயணத்தைத் தொடங்கிவிட்டதால் ரத்து செய்ய முடியாது.",
                    }
                    await message.answer(cannot_msgs.get(lang, cannot_msgs["si"]))
                    return
                await state.update_data(cancel_ride_id=ride_id, lang=lang)
                reason_prompts = {
                    "si": "ඔබගේ ගමන අවලංගු කිරීමට හේතුව කරුණාකර සඳහන් කරන්න:",
                    "en": "Please provide a reason for cancelling your ride:",
                    "ta": "உங்கள் சவாரியை ரத்து செய்வதற்கான காரணத்தைக் குறிப்பிடவும்:",
                }
                await message.answer(reason_prompts.get(lang, reason_prompts["si"]), reply_markup=ReplyKeyboardRemove())
                await state.set_state(RideState.waiting_for_cancel_reason)
            else:
                no_ride_msgs = {
                    "si": "ඔබට දැනට සක්‍රිය ගමනක් නොමැත.",
                    "en": "No active ride found to cancel.",
                    "ta": "ரத்து செய்ய செயலில் உள்ள சவாரி எதுவும் இல்லை.",
                }
                await message.answer(no_ride_msgs.get(lang, no_ride_msgs["si"]))
    except Exception as e:
        print("Cancel error:", e)


@dp.message(RideState.waiting_for_cancel_reason)
async def handle_cancel_reason(message: types.Message, state: FSMContext):
    reason = message.text or "Cancelled by passenger"
    data = await state.get_data()
    ride_id = data.get("cancel_ride_id")
    lang = await get_user_lang(str(message.from_user.id), state)

    if ride_id:
        try:
            session = await get_session()
            await session.post(f"{BACKEND_URL}/cancel_ride/", json={"ride_id": ride_id, "reason": reason})
            done_msgs = {
                "si": "✅ ගමන අවලංගු කරන ලදී. ඔබගේ ප්‍රතිචාරයට ස්තූතියි!",
                "en": "✅ Ride cancelled. Thank you for your feedback!",
                "ta": "✅ சவாரி ரத்து செய்யப்பட்டது. உங்கள் கருத்துக்கு நன்றி!",
            }
            await message.answer(done_msgs.get(lang, done_msgs["si"]))
        except Exception:
            await message.answer("❌ Error")
    await state.clear()


@dp.callback_query(F.data.startswith("rate_"))
async def handle_rating(call: CallbackQuery):
    parts = call.data.split("_")
    if len(parts) == 3:
        ride_id = int(parts[1])
        rating = int(parts[2])
        lang = await get_user_lang(str(call.from_user.id))
        try:
            session = await get_session()
            await session.post(f"{BACKEND_URL}/rate_ride/", json={"ride_id": ride_id, "rating": rating})
            stars = "⭐" * rating
            if lang == "en":
                suffix = f"\n\nYour rating: {stars}\nThank you for your feedback!"
                alert_txt = "Rating submitted!"
            elif lang == "ta":
                suffix = f"\n\nஉங்கள் மதிப்பீடு: {stars}\nஉங்கள் கருத்துக்கு நன்றி!"
                alert_txt = "மதிப்பீடு பதிவு செய்யப்பட்டது!"
            else:
                suffix = f"\n\nඔබ ලබා දුන් තරු ගණන: {stars}\nඔබගේ ප්‍රතිචාරයට ස්තූතියි!"
                alert_txt = "ස්තූතියි!"
            await call.message.edit_text((call.message.text or "") + suffix)
            await call.answer(alert_txt)
        except Exception as e:
            print("Rating Error:", e)
            await call.answer("Error", show_alert=True)


@dp.callback_query(F.data.startswith("retry_"))
async def handle_retry_ride(call: types.CallbackQuery):
    parts = call.data.split("_")
    ride_id = int(parts[1])
    retry_count = int(parts[2]) if len(parts) > 2 else 0
    user_id = str(call.from_user.id)
    lang = await get_user_lang(user_id)
    try:
        session = await get_session()
        async with session.get(f"{BACKEND_URL}/get_ride_details/{ride_id}") as resp2:
            ride_data = await resp2.json()

        if ride_data.get("status") == "success":
            r = ride_data["ride"]
            payload = {
                "passenger_id": user_id,
                "pickup_lat": r["pickup_lat"],
                "pickup_lon": r["pickup_lon"],
                "pickup_name": r.get("pickup_name", "Unknown"),
                "dropoff_lat": r["dropoff_lat"],
                "dropoff_lon": r["dropoff_lon"],
                "dropoff_name": r.get("dropoff_name", "Unknown"),
                "vehicle_type": r["vehicle_type"],
            }
            async with session.post(f"{BACKEND_URL}/request_ride/", json=payload) as resp3:
                resp_data = await resp3.json()

            new_ride_id = resp_data.get("ride_id")
            msgs = {
                "en": f"🔄 **New ride request sent!**\n\n🆔 Ride ID: `#{new_ride_id}`\n🔍 *Waiting for a driver to accept...*\n\n💡 *Type 'cancel' to cancel the ride.*",
                "ta": f"🔄 **புதிய சவாரி கோரிக்கை அனுப்பப்பட்டது!**\n\n🆔 சவாரி எண்: `#{new_ride_id}`\n🔍 *ஓட்டுநர் இணையும் வரை காத்திருக்கவும்...*\n\n💡 *ரத்து செய்ய 'cancel' என டைப் செய்யவும்.*",
                "si": f"🔄 **නව ගමන් ඉල්ලීමක් යවන ලදී!**\n\n🆔 ගමන් අංකය: `#{new_ride_id}`\n🔍 *රියදුරෙකු සම්බන්ධ වන තෙක් රැඳී සිටින්න...*\n\n💡 *ගමන අවලංගු කිරීමට 'cancel' ටයිප් කරන්න.*",
            }
            await call.message.edit_text(msgs.get(lang, msgs["si"]), parse_mode="Markdown")
            asyncio.create_task(check_ride_timeout(call.message, new_ride_id, call.bot, retry_count=retry_count + 1, lang=lang))
        else:
            await call.message.edit_text("❌ Error")
    except Exception as e:
        print("Retry error:", e)
        await call.answer("Error", show_alert=True)


@dp.callback_query(F.data.startswith("repost_"))
async def handle_repost_ride(call: types.CallbackQuery):
    await handle_retry_ride(call)


@dp.callback_query(F.data.startswith("cancel_") & ~F.data.startswith("cancel_ride"))
async def handle_not_now(call: types.CallbackQuery):
    lang = await get_user_lang(str(call.from_user.id))
    cancel_texts = {
        "si": "✅ ගමන අවලංගු කරන ලදී. ස්තූතියි!",
        "en": "✅ Ride cancelled. Thank you!",
        "ta": "✅ சவாரி ரத்து செய்யப்பட்டது. நன்றி!",
    }
    try:
        ride_id = int(call.data.split("_")[1])
        session = await get_session()
        await session.post(f"{BACKEND_URL}/cancel_ride/", json={"ride_id": ride_id, "reason": "Passenger chose not to retry"})
    except Exception as e:
        print("Not now error:", e)
    await call.message.edit_text(cancel_texts.get(lang, cancel_texts["si"]))


@dp.callback_query(F.data.startswith("sos_"))
async def handle_sos(call: types.CallbackQuery):
    try:
        ride_id = call.data.split("_")[1]
        user_id = str(call.from_user.id)
        lang = await get_user_lang(user_id)

        sos_info = {}
        session = await get_session()
        async with session.get(f"{BACKEND_URL}/get_sos_details/{ride_id}") as resp:
            data = await resp.json()
            if data.get("status") == "success":
                sos_info = data

        safety_number = sos_info.get("safety_number", "N/A")
        try:
            await session.post(
                f"{BACKEND_URL}/sos/trigger",
                json={"ride_id": int(ride_id), "user_id": user_id, "user_type": "passenger"},
            )
        except Exception as ex:
            print("Failed to trigger SOS on backend:", ex)

        if lang == "en":
            await call.message.answer(f"Share this info: 🚨 EMERGENCY: I am in a My Rider trip (Ride ID: #{ride_id}).")
            await call.message.answer_contact(phone_number="119", first_name="🚨 Police (Emergency)")
            if safety_number and safety_number != "N/A":
                await call.message.answer_contact(phone_number=safety_number, first_name="🛡️ My Safety Contact")
        elif lang == "ta":
            await call.message.answer(f"இந்த தகவலை பகிரவும்: 🚨 அவசரம்: நான் My Rider பயணத்தில் உள்ளேன் (சவாரி எண்: #{ride_id}).")
            await call.message.answer_contact(phone_number="119", first_name="🚨 காவல்துறை (119)")
            if safety_number and safety_number != "N/A":
                await call.message.answer_contact(phone_number=safety_number, first_name="🛡️ பாதுகாப்பு தொடர்பு")
        else:
            await call.message.answer(f"මෙම තොරතුරු බෙදාගන්න: 🚨 හදිසි අවස්ථාවක්: මම My Rider ගමනක සිටිමි (Ride ID: #{ride_id}).")
            await call.message.answer_contact(phone_number="119", first_name="🚨 පොලිස් හදිසි ඇමතුම් (119)")
            if safety_number and safety_number != "N/A":
                await call.message.answer_contact(phone_number=safety_number, first_name="🛡️ මගේ හදිසි ඇමතුම් අංකය")
        await call.answer()
    except Exception as e:
        print("SOS Error:", e)


async def check_ride_timeout(message, ride_id, bot_instance: Bot, retry_count=0, lang="si"):
    await asyncio.sleep(30)
    try:
        session = await get_session()
        async with session.get(f"{BACKEND_URL}/ride/{ride_id}") as response:
            if response.status == 200:
                data = await response.json()
                if data.get("ride_status") == "PENDING":
                    if retry_count == 0:
                        if lang == "en":
                            btn_yes, btn_no, prompt = "Yes, try again", "Not now", "No drivers accepted yet. Would you like to try again?"
                        elif lang == "ta":
                            btn_yes, btn_no, prompt = "ஆம், மீண்டும் முயற்சி", "இப்போது வேண்டாம்", "எந்த ஓட்டுநரும் இன்னும் ஏற்கவில்லை. மீண்டும் முயற்சிக்கவா?"
                        else:
                            btn_yes, btn_no, prompt = "ඔව්, නැවත සොයන්න", "දැන් එපා", "කිසිදු රියදුරෙකු තවම බාරගත්තේ නැත. නැවත උත්සාහ කරන්නද?"
                        keyboard = types.InlineKeyboardMarkup(
                            inline_keyboard=[
                                [
                                    types.InlineKeyboardButton(text=btn_yes, callback_data=f"retry_{ride_id}_0"),
                                    types.InlineKeyboardButton(text=btn_no, callback_data=f"cancel_{ride_id}"),
                                ]
                            ]
                        )
                        await bot_instance.send_message(message.chat.id, prompt, reply_markup=keyboard)
                    else:
                        if lang == "en":
                            b1, b2, b3, b4 = "Increase by LKR 50", "Keep current fare", "Custom Amount", "Cancel / Not now"
                            prompt = "Still no drivers. Would you like to increase the fare to attract a driver?"
                        elif lang == "ta":
                            b1, b2, b3, b4 = "ரூ. 50 உயர்த்தவும்", "தற்போதைய கட்டணம்", "வேறு தொகை", "ரத்து செய்"
                            prompt = "இன்னும் ஓட்டுநர்கள் இல்லை. ஓட்டுநரை ஈர்க்க கட்டணத்தை உயர்த்த விரும்புகிறீர்களா?"
                        else:
                            b1, b2, b3, b4 = "රු. 50 කින් වැඩි කරන්න", "මෙම ගාස්තුවම තබන්න", "වෙනත් මුදලක් එක් කරන්න", "අවලංගු කරන්න"
                            prompt = "තවමත් රියදුරන් නොමැත. රියදුරෙකු සම්බන්ධ කර ගැනීමට ගාස්තුව වැඩි කිරීමට කැමතිද?"
                        keyboard = types.InlineKeyboardMarkup(
                            inline_keyboard=[
                                [types.InlineKeyboardButton(text=b1, callback_data=f"bump_{ride_id}_50")],
                                [types.InlineKeyboardButton(text=b2, callback_data=f"retry_{ride_id}_1")],
                                [types.InlineKeyboardButton(text=b3, callback_data=f"custom_{ride_id}")],
                                [types.InlineKeyboardButton(text=b4, callback_data=f"cancel_{ride_id}")],
                            ]
                        )
                        await bot_instance.send_message(message.chat.id, prompt, reply_markup=keyboard)
    except Exception as e:
        print("Timeout check error:", e)


@dp.message(F.text & ~F.text.startswith("/"))
async def handle_chat_message(message: types.Message, state: FSMContext):
    await forward_if_active_ride(message, state)


@dp.callback_query(F.data.startswith("bump_"))
async def handle_bump_fare(call: CallbackQuery):
    parts = call.data.split("_")
    ride_id = parts[1]
    add_fare = float(parts[2])
    lang = await get_user_lang(str(call.from_user.id))
    session = await get_session()
    await session.post(f"{BACKEND_URL}/ride/retry", json={"ride_id": int(ride_id), "add_fare": add_fare})
    msgs = {
        "si": f"✅ ගාස්තුව රු. {add_fare} කින් වැඩි කර නැවත රියදුරන් සොයමින් පවතී...",
        "en": f"✅ Fare increased by LKR {add_fare}! Retrying...",
        "ta": f"✅ கட்டணம் ரூ. {add_fare} உயர்த்தப்பட்டது! மீண்டும் தேடுகிறது...",
    }
    await call.message.edit_text(msgs.get(lang, msgs["si"]))
    asyncio.create_task(check_ride_timeout(call.message, ride_id, call.bot, retry_count=2, lang=lang))


class CustomFareState(StatesGroup):
    waiting_for_fare = State()


@dp.callback_query(F.data.startswith("custom_"))
async def handle_custom_fare(call: CallbackQuery, state: FSMContext):
    ride_id = call.data.split("_")[1]
    lang = await get_user_lang(str(call.from_user.id), state)
    await state.update_data(ride_id=ride_id, msg_id=call.message.message_id, lang=lang)
    await state.set_state(CustomFareState.waiting_for_fare)
    prompts = {
        "si": "ගාස්තුවට එකතු කිරීමට කැමති මුදල ඇතුළත් කරන්න (උදා: 100):",
        "en": "Please enter the amount you want to add to the fare (e.g., 100):",
        "ta": "கட்டணத்துடன் சேர்க்க விரும்பும் தொகையை உள்ளிடவும் (எ.கா: 100):",
    }
    await call.message.edit_text(prompts.get(lang, prompts["si"]))


@dp.message(CustomFareState.waiting_for_fare)
async def process_custom_fare(message: types.Message, state: FSMContext):
    if message.text and await forward_if_active_ride(message, state):
        return
    lang = await get_user_lang(str(message.from_user.id), state)
    try:
        add_fare = float(message.text)
        if add_fare <= 0 or add_fare > 50000:
            raise ValueError("Out of range")
        data = await state.get_data()
        ride_id = data.get("ride_id")
        session = await get_session()
        await session.post(f"{BACKEND_URL}/ride/retry", json={"ride_id": int(ride_id), "add_fare": add_fare})
        msgs = {
            "si": f"✅ ගාස්තුව රු. {add_fare} කින් වැඩි කර නැවත රියදුරන් සොයමින් පවතී...",
            "en": f"✅ Fare increased by LKR {add_fare}! Retrying...",
            "ta": f"✅ கட்டணம் ரூ. {add_fare} உயர்த்தப்பட்டது! மீண்டும் தேடுகிறது...",
        }
        await message.reply(msgs.get(lang, msgs["si"]))
        asyncio.create_task(check_ride_timeout(message, ride_id, message.bot, retry_count=2, lang=lang))
        await state.clear()
    except ValueError:
        err_msgs = {
            "si": "කරුණාකර නිවැරදි අගයක් ඇතුළත් කරන්න.",
            "en": "Please enter a valid positive amount.",
            "ta": "தயவுசெய்து சரியான எண்ணை உள்ளிடவும்.",
        }
        await message.reply(err_msgs.get(lang, err_msgs["si"]))


# ─── Protected Admin Commands (/setadmin <ADMIN_API_KEY>, /adminid) ────────────
@dp.message(F.text.startswith("/setadmin"))
async def cmd_set_admin(message: types.Message):
    chat_id = str(message.from_user.id)
    parts = (message.text or "").strip().split(maxsplit=1)
    supplied_secret = parts[1] if len(parts) > 1 else ""

    if not is_authorized_admin(chat_id, supplied_secret):
        await message.answer("⛔ Unauthorized. Provide a valid ADMIN_API_KEY: `/setadmin <ADMIN_API_KEY>`", parse_mode="Markdown")
        return

    save_admin_chat_id(chat_id)
    await message.answer(
        f"✅ **Admin registered successfully!**\n\nTelegram ID: `{chat_id}`\nEmergency SOS alerts will be routed here. 🚨",
        parse_mode="Markdown",
    )


@dp.message(F.text == "/adminid")
async def cmd_show_admin(message: types.Message):
    chat_id = str(message.from_user.id)
    if not is_authorized_admin(chat_id):
        await message.answer("⛔ Unauthorized.")
        return
    current = load_admin_chat_id()
    if current:
        await message.answer(f"📋 Current admin chat ID: `{current}`", parse_mode="Markdown")
    else:
        await message.answer("⚠️ No admin set yet.")


async def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN", TOKEN).strip()
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN environment variable is required to start bot.py")
    bot_instance = Bot(token=token)
    await bot_instance.delete_webhook(drop_pending_updates=False)
    print("My Rider Telegram Bot Started (polling mode)...")
    try:
        await dp.start_polling(bot_instance)
    finally:
        await close_http_session()
        await bot_instance.session.close()


if __name__ == "__main__":
    asyncio.run(main())
