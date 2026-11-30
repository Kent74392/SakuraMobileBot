import asyncio
import hashlib
import hmac
import html
import json
import logging
import os
import secrets
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl

from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BotCommand,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    Message,
    WebAppInfo,
)
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не найден в переменных окружения!")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# ==================== ДАННЫЕ И БЛОКИРОВКИ ====================
DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

ACCOUNTS_FILE = DATA_DIR / "accounts.json"
FORUM_FILE = DATA_DIR / "forum.json"
USERS_FILE = DATA_DIR / "users.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
COOLDOWNS_FILE = DATA_DIR / "cooldowns.json"

IO_LOCK = asyncio.Lock()

ADMIN_NICKNAME = "Test_Test"
ADMIN_DEFAULT_PASS = "Kent2027"
COOLDOWN_HOURS = 1

ROLES_CATALOG = [
    {"id": "user", "name": "Пользователь", "color": "role-user"},
    {"id": "legend", "name": "Легенда", "color": "role-legend"},
    {"id": "moderator", "name": "Модератор", "color": "role-mod"},
    {"id": "admin", "name": "Администратор", "color": "role-admin"},
    {"id": "gs", "name": "Главный следящий", "color": "role-gs"},
    {"id": "zgs", "name": "Зам. Главного следящего", "color": "role-zgs"},
    {"id": "senior_admin", "name": "Старший Администратор", "color": "role-senior-admin"},
    {"id": "zga", "name": "Зам. Главного администратора", "color": "role-zga"},
    {"id": "ga", "name": "Главный Администратор", "color": "role-ga"},
    {"id": "spec_admin", "name": "Спец администратор", "color": "role-spec"},
    {"id": "founder", "name": "Основатель", "color": "role-red"},
    {"id": "dev", "name": "Разработчик", "color": "role-red"},
    {"id": "tester", "name": "Тестер", "color": "role-red"},
    {"id": "media", "name": "Медиа", "color": "role-media"},
    {"id": "project_team", "name": "Команда проекта", "color": "role-red"},
]

VALID_ROLE_IDS = {r["id"] for r in ROLES_CATALOG}

GOS_ORGS = [
    "Правительство области",
    "Армия России",
    "Городская больница",
    "ГТРК / СМИ",
    "МВД / Полиция",
    "ФСБ",
    "МЧС",
]

OPG_ORGS = [
    "ОПГ Тамбовское",
    "ОПГ Оффники",
    "ОПГ Спартак",
]

ALL_LEADER_ORGS = GOS_ORGS + OPG_ORGS


def load_json_sync(path: Path, default):
    if not path.exists():
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json_sync(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    tmp.replace(path)


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    if not salt:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000
    ).hex()
    return salt, digest


def verify_password(password: str, salt: str, expected_digest: str) -> bool:
    _, calc = hash_password(password, salt)
    return hmac.compare_digest(calc, expected_digest)


def default_forum_data() -> dict:
    now = datetime.now().isoformat()
    return {
        "threads": [
            {
                "id": "t_news_1",
                "section": "news",
                "org": None,
                "tag": "ВАЖНО",
                "title": "Добро пожаловать на форум Sakura Mobile!",
                "author": ADMIN_NICKNAME,
                "author_role": "founder",
                "pinned": True,
                "votes": 24,
                "voters": [],
                "created_at": now,
                "posts": [
                    {
                        "id": "p_1",
                        "author": ADMIN_NICKNAME,
                        "author_role": "founder",
                        "text": "Форум проекта Sakura Mobile запущен! Здесь вы найдёте новости, правила, разделы организаций, отчётность о проведении рейдов, заявки на лидерство и предложения по улучшению.",
                        "created_at": now,
                    }
                ],
            },
            {
                "id": "t_rules_1",
                "section": "server_rules",
                "org": None,
                "tag": "ПРАВИЛА",
                "title": "Основные правила сервера Sakura Mobile #1",
                "author": ADMIN_NICKNAME,
                "author_role": "ga",
                "pinned": True,
                "votes": 18,
                "voters": [],
                "created_at": now,
                "posts": [
                    {
                        "id": "p_2",
                        "author": ADMIN_NICKNAME,
                        "author_role": "ga",
                        "text": "1. Соблюдайте правила RolePlay и уважение к игрокам и администрации.\n2. Запрещены читы, покупка/продажа игровой валюты и сливы.\n3. Спорные ситуации решаются через раздел «Жалобы».",
                        "created_at": now,
                    }
                ],
            },
            {
                "id": "t_sugg_1",
                "section": "suggestions",
                "org": None,
                "tag": "ИДЕЯ",
                "title": "Улучшение системы фракций и рейдов",
                "author": ADMIN_NICKNAME,
                "author_role": "legend",
                "pinned": False,
                "votes": 12,
                "voters": [],
                "created_at": now,
                "posts": [
                    {
                        "id": "p_3",
                        "author": ADMIN_NICKNAME,
                        "author_role": "legend",
                        "text": "Предлагаю добавить больше совместных RP-сценариев и расширить отчётность о проведении рейдов для силовых структур.",
                        "created_at": now,
                    }
                ],
            },
            {
                "id": "t_gos_raid_1",
                "section": "gos",
                "org": "ФСБ",
                "tag": "РЕЙД",
                "title": "Отчётность о проведении рейдов — ФСБ",
                "author": ADMIN_NICKNAME,
                "author_role": "gs",
                "pinned": True,
                "votes": 9,
                "voters": [],
                "created_at": now,
                "posts": [
                    {
                        "id": "p_4",
                        "author": ADMIN_NICKNAME,
                        "author_role": "gs",
                        "text": "Форма подачи отчёта о проведении рейда:\n1. Ваш Nick_Name и должность:\n2. Участники рейда:\n3. Дата и время проведения:\n4. Доказательства (ссылка):",
                        "created_at": now,
                    }
                ],
            },
        ],
        "wall_posts": {
            ADMIN_NICKNAME.lower(): [
                {
                    "id": "w_1",
                    "author": ADMIN_NICKNAME,
                    "author_role": "founder",
                    "text": "Аккаунт администратора форума Sakura Mobile активирован.",
                    "created_at": now,
                }
            ]
        },
    }


def ensure_seed_data_sync():
    acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
    if not isinstance(acc_data, dict):
        acc_data = {"by_nick": {}, "tg_sessions": {}}
    if not isinstance(acc_data.get("by_nick"), dict):
        acc_data["by_nick"] = {}
    if not isinstance(acc_data.get("tg_sessions"), dict):
        acc_data["tg_sessions"] = {}
    if not isinstance(acc_data.get("web_sessions"), dict):
        acc_data["web_sessions"] = {}

    admin_key = ADMIN_NICKNAME.lower()
    if admin_key not in acc_data["by_nick"] or not isinstance(acc_data["by_nick"][admin_key], dict):
        salt, digest = hash_password(ADMIN_DEFAULT_PASS)
        acc_data["by_nick"][admin_key] = {
            "nickname": ADMIN_NICKNAME,
            "salt": salt,
            "password_hash": digest,
            "roles": ["founder", "admin", "legend", "user"],
            "banner": "role-red",
            "status_text": "Руководство Sakura Mobile",
            "reactions": 15,
            "points": 100,
            "created_at": datetime.now().isoformat(),
        }
    else:
        adm = acc_data["by_nick"][admin_key]
        if not isinstance(adm.get("roles"), list):
            adm["roles"] = ["founder", "admin", "legend", "user"]
        if "founder" not in adm["roles"]:
            adm["roles"].insert(0, "founder")
        if not adm.get("salt") or not adm.get("password_hash"):
            salt, digest = hash_password(ADMIN_DEFAULT_PASS)
            adm["salt"] = salt
            adm["password_hash"] = digest
        adm.setdefault("banner", "role-red")
        adm.setdefault("status_text", "Руководство Sakura Mobile")
        adm.setdefault("reactions", 15)
        adm.setdefault("points", 100)
        adm.setdefault("created_at", datetime.now().isoformat())

    save_json_sync(ACCOUNTS_FILE, acc_data)

    forum_data = load_json_sync(FORUM_FILE, None)
    if not isinstance(forum_data, dict) or not isinstance(forum_data.get("threads"), list):
        save_json_sync(FORUM_FILE, default_forum_data())
    else:
        if not isinstance(forum_data.get("wall_posts"), dict):
            forum_data["wall_posts"] = {}
        save_json_sync(FORUM_FILE, forum_data)

    settings_data = load_json_sync(SETTINGS_FILE, None)
    if not isinstance(settings_data, dict):
        settings_data = {"leader_open": {org: True for org in ALL_LEADER_ORGS}}
    elif not isinstance(settings_data.get("leader_open"), dict):
        settings_data["leader_open"] = {org: True for org in ALL_LEADER_ORGS}
    else:
        for org in ALL_LEADER_ORGS:
            if not isinstance(settings_data["leader_open"].get(org), bool):
                settings_data["leader_open"][org] = True
    save_json_sync(SETTINGS_FILE, settings_data)

    users_data = load_json_sync(USERS_FILE, None)
    if not isinstance(users_data, list):
        save_json_sync(USERS_FILE, [])

    cd_data = load_json_sync(COOLDOWNS_FILE, None)
    if not isinstance(cd_data, dict):
        save_json_sync(COOLDOWNS_FILE, {})


def get_role_meta(role_id: str | None) -> dict:
    for r in ROLES_CATALOG:
        if r["id"] == role_id:
            return r
    return {"id": "user", "name": "Пользователь", "color": "role-user"}


def is_admin_account(acc: dict | None) -> bool:
    if not acc:
        return False
    return (acc.get("nickname") or "").lower() == ADMIN_NICKNAME.lower()


def user_stats_for_nick(nickname: str, acc: dict, forum_data: dict) -> dict:
    nick_l = nickname.lower()
    threads = forum_data.get("threads", [])
    thread_count = sum(1 for t in threads if (t.get("author") or "").lower() == nick_l)
    post_count = 0
    for t in threads:
        for p in t.get("posts", []):
            if (p.get("author") or "").lower() == nick_l:
                post_count += 1
    return {
        "messages": thread_count + post_count,
        "threads": thread_count,
        "reactions": int(acc.get("reactions", 0)),
        "points": int(acc.get("points", 0)) + (thread_count + post_count) * 5,
    }


def check_cooldown_sync(cd_key: str) -> tuple[bool, int]:
    cd = load_json_sync(COOLDOWNS_FILE, {})
    if not isinstance(cd, dict):
        return True, 0
    last = cd.get(cd_key)
    if not last:
        return True, 0
    try:
        last_dt = datetime.fromisoformat(last)
    except Exception:
        return True, 0
    elapsed = datetime.now() - last_dt
    limit = timedelta(hours=COOLDOWN_HOURS)
    if elapsed >= limit:
        return True, 0
    return False, int((limit - elapsed).total_seconds())


def set_cooldown_sync(cd_key: str):
    cd = load_json_sync(COOLDOWNS_FILE, {})
    if not isinstance(cd, dict):
        cd = {}
    cd[cd_key] = datetime.now().isoformat()
    save_json_sync(COOLDOWNS_FILE, cd)


# ==================== TELEGRAM BOT (/start) ====================
def resolve_webapp_url() -> str:
    raw = (
        os.getenv("WEBAPP_URL")
        or os.getenv("DOMAIN")
        or os.getenv("BOTHHOST_DOMAIN")
        or os.getenv("WEB_HOST")
        or ""
    ).strip()
    if not raw:
        return ""
    if not raw.startswith("http"):
        raw = "https://" + raw
    return raw.rstrip("/") + "/"


def build_start_keyboard() -> InlineKeyboardMarkup:
    url = resolve_webapp_url()
    if url:
        btn = InlineKeyboardButton(text="𝑭𝒐𝒓𝒖𝒎 𝑺𝒂𝒌𝒖𝒓𝒂 𝑴𝒐𝒃𝒊𝒍𝒆", web_app=WebAppInfo(url=url))
    else:
        btn = InlineKeyboardButton(text="𝑭𝒐𝒓𝒖𝒎 𝑺𝒂𝒌𝒖𝒓𝒂 𝑴𝒐𝒃𝒊𝒍𝒆", callback_data="no_webapp_url")
    return InlineKeyboardMarkup(inline_keyboard=[[btn]])


@dp.message(CommandStart())
async def cmd_start(message: Message):
    user = message.from_user
    raw_name = (user.full_name or user.username or "игрок").strip() if user else "игрок"
    safe_name = html.escape(raw_name)

    if user:
        async with IO_LOCK:
            users = load_json_sync(USERS_FILE, [])
            if not isinstance(users, list):
                users = []
            found = False
            for u in users:
                if isinstance(u, dict) and u.get("id") == user.id:
                    u["username"] = user.username
                    u["full_name"] = raw_name
                    found = True
                    break
            if not found:
                users.append({
                    "id": user.id,
                    "username": user.username,
                    "full_name": raw_name,
                    "joined": datetime.now().isoformat(),
                })
            save_json_sync(USERS_FILE, users)

    text = f"Привет, {safe_name}!\n\nРады видеть тебя на проекте Sakura Mobile."
    await message.answer(text, reply_markup=build_start_keyboard())


@dp.callback_query(F.data == "no_webapp_url")
async def cb_no_webapp_url(callback):
    await callback.answer(
        "Укажите WEBAPP_URL или DOMAIN в настройках Bothost.",
        show_alert=True,
    )


# ==================== WEB & API (aiohttp) ====================
STATIC_DIR = Path(__file__).parent / "static" / "miniapp"
WEB_PORT = int(os.getenv("PORT", os.getenv("WEB_PORT", "3000")))


def validate_init_data(init_data: str) -> dict | None:
    if not init_data:
        return None
    try:
        parsed = dict(parse_qsl(init_data, keep_blank_values=True))
        received_hash = parsed.pop("hash", None)
        if not received_hash:
            return None
        data_check = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
        secret_key = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        calculated = hmac.new(secret_key, data_check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calculated, received_hash):
            return None
        user_raw = parsed.get("user", "{}")
        return json.loads(user_raw) if user_raw else {}
    except Exception as e:
        logger.error(f"initData error: {e}")
        return None


def get_session_account_sync(request: web.Request, acc_data: dict) -> tuple[dict | None, int | None]:
    init_data = request.headers.get("X-Telegram-Init-Data", "")
    tg_user = validate_init_data(init_data)
    tg_id = int(tg_user["id"]) if tg_user and tg_user.get("id") else None

    if tg_id is not None:
        nick = acc_data.get("tg_sessions", {}).get(str(tg_id))
        if nick and nick.lower() in acc_data.get("by_nick", {}):
            return acc_data["by_nick"][nick.lower()], tg_id

    token = request.headers.get("X-Forum-Session", "").strip()
    if token:
        sessions = acc_data.get("web_sessions", {})
        nick = sessions.get(token)
        if nick and nick.lower() in acc_data.get("by_nick", {}):
            return acc_data["by_nick"][nick.lower()], tg_id

    return None, tg_id


def serialize_account(acc: dict, forum_data: dict, viewer_acc: dict | None = None) -> dict:
    nick = acc["nickname"]
    roles_ids = acc.get("roles") or ["user"]
    roles_full = [get_role_meta(rid) for rid in roles_ids]
    primary_role = roles_full[0] if roles_full else get_role_meta("user")
    banner = acc.get("banner") or primary_role["color"]
    stats = user_stats_for_nick(nick, acc, forum_data)
    nick_l = nick.lower()
    wall = forum_data.get("wall_posts", {}).get(nick_l, [])

    return {
        "nickname": nick,
        "roles": roles_full,
        "primary_role": primary_role,
        "banner": banner,
        "status_text": acc.get("status_text", ""),
        "created_at": acc.get("created_at", ""),
        "is_admin": is_admin_account(acc),
        "can_manage": is_admin_account(viewer_acc) or (
            viewer_acc and viewer_acc.get("nickname", "").lower() == nick_l
        ),
        "stats": stats,
        "wall": wall,
    }


async def api_boot(request: web.Request):
    async with IO_LOCK:
        acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
        forum_data = load_json_sync(FORUM_FILE, default_forum_data())
        settings_data = load_json_sync(SETTINGS_FILE, {"leader_open": {org: True for org in ALL_LEADER_ORGS}})
        users_data = load_json_sync(USERS_FILE, [])

        leader_open = settings_data.get("leader_open") if isinstance(settings_data, dict) else {}
        if not isinstance(leader_open, dict):
            leader_open = {org: True for org in ALL_LEADER_ORGS}

        viewer, _ = get_session_account_sync(request, acc_data)
        viewer_payload = serialize_account(viewer, forum_data, viewer) if viewer else None

        all_users_public = [
            {
                "nickname": u["nickname"],
                "primary_role": get_role_meta((u.get("roles") or ["user"])[0]),
                "banner": u.get("banner") or get_role_meta((u.get("roles") or ["user"])[0])["color"],
            }
            for u in acc_data.get("by_nick", {}).values()
            if isinstance(u, dict) and u.get("nickname")
        ]

    return web.json_response({
        "ok": True,
        "account": viewer_payload,
        "roles_catalog": ROLES_CATALOG,
        "gos_orgs": GOS_ORGS,
        "opg_orgs": OPG_ORGS,
        "leader_open": leader_open,
        "threads": forum_data.get("threads", []),
        "users_list": all_users_public,
        "stats": {
            "bot_users": len(users_data) if isinstance(users_data, list) else 0,
            "registered_accounts": len(acc_data.get("by_nick", {})),
            "threads": len(forum_data.get("threads", [])),
        },
    })


async def api_auth_register(request: web.Request):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Неверный формат запроса"}, status=400)

    nickname = (body.get("nickname") or "").strip()
    password = body.get("password") or ""

    if len(nickname) < 3 or len(nickname) > 24:
        return web.json_response({"ok": False, "error": "Nickname должен быть от 3 до 24 символов"})
    if len(password) < 4:
        return web.json_response({"ok": False, "error": "Пароль должен быть не менее 4 символов"})

    init_data = request.headers.get("X-Telegram-Init-Data", "")
    tg_user = validate_init_data(init_data)
    tg_id = int(tg_user["id"]) if tg_user and tg_user.get("id") else None

    async with IO_LOCK:
        acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
        forum_data = load_json_sync(FORUM_FILE, default_forum_data())
        key = nickname.lower()
        if key in acc_data["by_nick"]:
            return web.json_response({"ok": False, "error": "Такой Nickname уже зарегистрирован"})

        salt, digest = hash_password(password)
        account = {
            "nickname": nickname,
            "salt": salt,
            "password_hash": digest,
            "roles": ["user"],
            "banner": "role-user",
            "status_text": "Игрок Sakura Mobile",
            "reactions": 0,
            "points": 0,
            "created_at": datetime.now().isoformat(),
        }
        acc_data["by_nick"][key] = account
        acc_data.setdefault("web_sessions", {})
        session_token = secrets.token_urlsafe(24)
        acc_data["web_sessions"][session_token] = nickname
        if tg_id is not None:
            acc_data.setdefault("tg_sessions", {})[str(tg_id)] = nickname

        save_json_sync(ACCOUNTS_FILE, acc_data)
        serialized = serialize_account(account, forum_data, account)

    return web.json_response({"ok": True, "session_token": session_token, "account": serialized})


async def api_auth_login(request: web.Request):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Неверный формат запроса"}, status=400)

    nickname = (body.get("nickname") or "").strip()
    password = body.get("password") or ""

    init_data = request.headers.get("X-Telegram-Init-Data", "")
    tg_user = validate_init_data(init_data)
    tg_id = int(tg_user["id"]) if tg_user and tg_user.get("id") else None

    async with IO_LOCK:
        acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
        forum_data = load_json_sync(FORUM_FILE, default_forum_data())
        acc = acc_data["by_nick"].get(nickname.lower())
        if not acc or not verify_password(password, acc["salt"], acc["password_hash"]):
            return web.json_response({"ok": False, "error": "Неверный Nickname или пароль"})

        acc_data.setdefault("web_sessions", {})
        session_token = secrets.token_urlsafe(24)
        acc_data["web_sessions"][session_token] = acc["nickname"]
        if tg_id is not None:
            acc_data.setdefault("tg_sessions", {})[str(tg_id)] = acc["nickname"]

        save_json_sync(ACCOUNTS_FILE, acc_data)
        serialized = serialize_account(acc, forum_data, acc)

    return web.json_response({"ok": True, "session_token": session_token, "account": serialized})


async def api_auth_logout(request: web.Request):
    init_data = request.headers.get("X-Telegram-Init-Data", "")
    tg_user = validate_init_data(init_data)
    token = request.headers.get("X-Forum-Session", "").strip()

    async with IO_LOCK:
        acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
        if tg_user and tg_user.get("id"):
            acc_data.get("tg_sessions", {}).pop(str(int(tg_user["id"])), None)
        if token:
            acc_data.get("web_sessions", {}).pop(token, None)
        save_json_sync(ACCOUNTS_FILE, acc_data)

    return web.json_response({"ok": True})


async def api_profile_get(request: web.Request):
    target_nick = (request.query.get("nickname") or "").strip()
    async with IO_LOCK:
        acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
        forum_data = load_json_sync(FORUM_FILE, default_forum_data())
        viewer, _ = get_session_account_sync(request, acc_data)
        nick_lookup = (target_nick or (viewer["nickname"] if viewer else "")).lower()
        target = acc_data["by_nick"].get(nick_lookup)
        if not target:
            return web.json_response({"ok": False, "error": "Профиль не найден"}, status=404)
        payload = serialize_account(target, forum_data, viewer)
    return web.json_response({"ok": True, "profile": payload})


async def api_profile_update(request: web.Request):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Неверный запрос"}, status=400)

    async with IO_LOCK:
        acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
        forum_data = load_json_sync(FORUM_FILE, default_forum_data())
        viewer, _ = get_session_account_sync(request, acc_data)
        if not viewer:
            return web.json_response({"ok": False, "error": "Войдите в аккаунт"}, status=401)

        target_nick = (body.get("nickname") or viewer["nickname"]).strip().lower()
        target = acc_data["by_nick"].get(target_nick)
        if not target:
            return web.json_response({"ok": False, "error": "Профиль не найден"}, status=404)

        is_self = viewer["nickname"].lower() == target_nick
        is_adm = is_admin_account(viewer)
        if not (is_self or is_adm):
            return web.json_response({"ok": False, "error": "Нет прав для редактирования профиля"}, status=403)

        if "status_text" in body:
            target["status_text"] = (body.get("status_text") or "").strip()[:120]

        if "banner" in body:
            banner = (body.get("banner") or "").strip()
            allowed_banners = {r["color"] for r in ROLES_CATALOG}
            if banner in allowed_banners:
                target["banner"] = banner

        save_json_sync(ACCOUNTS_FILE, acc_data)
        payload = serialize_account(target, forum_data, viewer)

    return web.json_response({"ok": True, "profile": payload})


async def api_profile_wall_post(request: web.Request):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Неверный запрос"}, status=400)

    text = (body.get("text") or "").strip()
    if not text or len(text) > 500:
        return web.json_response({"ok": False, "error": "Сообщение должно быть от 1 до 500 символов"})

    target_nick = (body.get("nickname") or "").strip().lower()

    async with IO_LOCK:
        acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
        forum_data = load_json_sync(FORUM_FILE, default_forum_data())
        viewer, _ = get_session_account_sync(request, acc_data)
        if not viewer:
            return web.json_response({"ok": False, "error": "Войдите в аккаунт"}, status=401)

        nick_key = target_nick or viewer["nickname"].lower()
        if nick_key not in acc_data["by_nick"]:
            return web.json_response({"ok": False, "error": "Профиль не найден"}, status=404)

        forum_data.setdefault("wall_posts", {}).setdefault(nick_key, [])
        entry = {
            "id": f"w_{secrets.token_hex(5)}",
            "author": viewer["nickname"],
            "author_role": (viewer.get("roles") or ["user"])[0],
            "text": text,
            "created_at": datetime.now().isoformat(),
        }
        forum_data["wall_posts"][nick_key].insert(0, entry)
        save_json_sync(FORUM_FILE, forum_data)

    return web.json_response({"ok": True, "post": entry})


async def api_profile_wall_delete(request: web.Request):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Неверный запрос"}, status=400)

    target_nick = (body.get("nickname") or "").strip().lower()
    post_id = (body.get("post_id") or "").strip()

    async with IO_LOCK:
        acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
        forum_data = load_json_sync(FORUM_FILE, default_forum_data())
        viewer, _ = get_session_account_sync(request, acc_data)
        if not viewer:
            return web.json_response({"ok": False, "error": "Войдите в аккаунт"}, status=401)

        wall = forum_data.get("wall_posts", {}).get(target_nick, [])
        item = next((x for x in wall if x.get("id") == post_id), None)
        if not item:
            return web.json_response({"ok": False, "error": "Сообщение не найдено"}, status=404)

        can_del = (
            is_admin_account(viewer)
            or item.get("author", "").lower() == viewer["nickname"].lower()
            or target_nick == viewer["nickname"].lower()
        )
        if not can_del:
            return web.json_response({"ok": False, "error": "Нет прав на удаление"}, status=403)

        forum_data["wall_posts"][target_nick] = [x for x in wall if x.get("id") != post_id]
        save_json_sync(FORUM_FILE, forum_data)

    return web.json_response({"ok": True})


async def api_thread_create(request: web.Request):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Неверный запрос"}, status=400)

    section = (body.get("section") or "").strip()
    org = (body.get("org") or "").strip() or None
    title = (body.get("title") or "").strip()
    text = (body.get("text") or "").strip()
    tag = (body.get("tag") or "").strip()[:16]

    allowed_sections = {"news", "suggestions", "server_rules", "complaints", "gos", "opg", "leader_apps"}
    if section not in allowed_sections:
        return web.json_response({"ok": False, "error": "Неизвестный раздел"}, status=400)
    if len(title) < 3 or len(title) > 120:
        return web.json_response({"ok": False, "error": "Заголовок должен быть от 3 до 120 символов"})
    if len(text) < 3 or len(text) > 4000:
        return web.json_response({"ok": False, "error": "Текст должен быть от 3 до 4000 символов"})

    async with IO_LOCK:
        acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
        forum_data = load_json_sync(FORUM_FILE, default_forum_data())
        settings_data = load_json_sync(SETTINGS_FILE, {"leader_open": {org: True for org in ALL_LEADER_ORGS}})

        viewer, tg_id = get_session_account_sync(request, acc_data)
        if not viewer:
            return web.json_response({"ok": False, "error": "Войдите в аккаунт для создания темы"}, status=401)

        if section in ("news", "server_rules") and not is_admin_account(viewer):
            return web.json_response({"ok": False, "error": "Создавать темы в этом разделе может только администрация"}, status=403)

        leader_open = settings_data.get("leader_open") if isinstance(settings_data, dict) else {}
        if section == "leader_apps" and org and isinstance(leader_open, dict):
            if not leader_open.get(org, True) and not is_admin_account(viewer):
                return web.json_response({"ok": False, "error": f"Набор на лидера {org} сейчас закрыт"})

        nick = viewer["nickname"]
        cd_raw = f"tg:{tg_id}" if tg_id else f"nick:{nick.lower()}"
        cd_hash = hashlib.sha256(cd_raw.encode("utf-8")).hexdigest()[:16]
        if not is_admin_account(viewer):
            ok_cd, rem = check_cooldown_sync(f"create:{cd_hash}")
            if not ok_cd:
                mins = max(1, rem // 60)
                return web.json_response({"ok": False, "error": f"Подождите {mins} мин. перед созданием новой темы"})

        now = datetime.now().isoformat()
        primary_role = (viewer.get("roles") or ["user"])[0]
        default_tags = {
            "news": "НОВОСТИ",
            "suggestions": "ПРЕДЛОЖЕНИЕ",
            "server_rules": "ПРАВИЛА",
            "complaints": "ЖАЛОБА",
            "gos": "ГОС",
            "opg": "ОПГ",
            "leader_apps": "ЗАЯВКА",
        }
        thread_id = f"t_{secrets.token_hex(5)}"
        new_thread = {
            "id": thread_id,
            "section": section,
            "org": org,
            "tag": tag or default_tags.get(section, "ТЕМА"),
            "title": title,
            "author": nick,
            "author_role": primary_role,
            "pinned": False,
            "votes": 0,
            "voters": [],
            "created_at": now,
            "posts": [
                {
                    "id": f"p_{secrets.token_hex(5)}",
                    "author": nick,
                    "author_role": primary_role,
                    "text": text,
                    "created_at": now,
                }
            ],
        }
        forum_data.setdefault("threads", []).insert(0, new_thread)
        save_json_sync(FORUM_FILE, forum_data)
        if not is_admin_account(viewer):
            set_cooldown_sync(f"create:{cd_hash}")

    return web.json_response({"ok": True, "thread": new_thread})


async def api_thread_reply(request: web.Request):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Неверный запрос"}, status=400)

    thread_id = (body.get("thread_id") or "").strip()
    text = (body.get("text") or "").strip()
    if not thread_id or not text or len(text) > 4000:
        return web.json_response({"ok": False, "error": "Введите текст ответа (до 4000 символов)"})

    async with IO_LOCK:
        acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
        forum_data = load_json_sync(FORUM_FILE, default_forum_data())
        viewer, _ = get_session_account_sync(request, acc_data)
        if not viewer:
            return web.json_response({"ok": False, "error": "Войдите в аккаунт для ответа"}, status=401)

        thread = next((t for t in forum_data.get("threads", []) if t.get("id") == thread_id), None)
        if not thread:
            return web.json_response({"ok": False, "error": "Тема не найдена"}, status=404)

        post = {
            "id": f"p_{secrets.token_hex(5)}",
            "author": viewer["nickname"],
            "author_role": (viewer.get("roles") or ["user"])[0],
            "text": text,
            "created_at": datetime.now().isoformat(),
        }
        thread.setdefault("posts", []).append(post)
        save_json_sync(FORUM_FILE, forum_data)

    return web.json_response({"ok": True, "post": post, "thread": thread})


async def api_thread_vote(request: web.Request):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Неверный запрос"}, status=400)

    thread_id = (body.get("thread_id") or "").strip()
    delta = 1 if int(body.get("delta", 1)) >= 0 else -1

    async with IO_LOCK:
        acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
        forum_data = load_json_sync(FORUM_FILE, default_forum_data())
        viewer, _ = get_session_account_sync(request, acc_data)
        if not viewer:
            return web.json_response({"ok": False, "error": "Войдите в аккаунт для голосования"}, status=401)

        thread = next((t for t in forum_data.get("threads", []) if t.get("id") == thread_id), None)
        if not thread:
            return web.json_response({"ok": False, "error": "Тема не найдена"}, status=404)

        nick_l = viewer["nickname"].lower()
        voters = set(thread.get("voters") or [])
        vote_key = f"{nick_l}:{delta}"
        if vote_key in voters:
            return web.json_response({"ok": False, "error": "Вы уже учли этот голос"})

        voters.add(vote_key)
        thread["voters"] = list(voters)
        thread["votes"] = int(thread.get("votes", 0)) + delta
        save_json_sync(FORUM_FILE, forum_data)

    return web.json_response({"ok": True, "votes": thread["votes"]})


async def api_admin_assign_role(request: web.Request):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Неверный запрос"}, status=400)

    target_nick = (body.get("nickname") or "").strip().lower()
    role_id = (body.get("role_id") or "").strip()
    mode = (body.get("mode") or "set_primary").strip()

    if role_id not in VALID_ROLE_IDS:
        return web.json_response({"ok": False, "error": "Неизвестная роль"})

    async with IO_LOCK:
        acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
        forum_data = load_json_sync(FORUM_FILE, default_forum_data())
        viewer, _ = get_session_account_sync(request, acc_data)
        if not is_admin_account(viewer):
            return web.json_response({"ok": False, "error": "Доступ запрещён"}, status=403)

        target = acc_data["by_nick"].get(target_nick)
        if not target:
            return web.json_response({"ok": False, "error": "Пользователь не найден"})

        roles = list(target.get("roles") or ["user"])
        role_meta = get_role_meta(role_id)

        if mode == "set_primary":
            roles = [role_id] + [r for r in roles if r != role_id]
            target["banner"] = role_meta["color"]
        elif mode == "add":
            if role_id not in roles:
                roles.append(role_id)
            target["banner"] = role_meta["color"]
        elif mode == "remove":
            roles = [r for r in roles if r != role_id]
            if not roles:
                roles = ["user"]
            target["banner"] = get_role_meta(roles[0])["color"]

        target["roles"] = roles
        save_json_sync(ACCOUNTS_FILE, acc_data)
        serialized = serialize_account(target, forum_data, viewer)

    return web.json_response({"ok": True, "profile": serialized})


async def api_admin_toggle_leader(request: web.Request):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Неверный запрос"}, status=400)

    org = (body.get("org") or "").strip()
    if org not in ALL_LEADER_ORGS:
        return web.json_response({"ok": False, "error": "Организация не найдена"})

    async with IO_LOCK:
        acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
        viewer, _ = get_session_account_sync(request, acc_data)
        if not is_admin_account(viewer):
            return web.json_response({"ok": False, "error": "Доступ запрещён"}, status=403)

        settings_data = load_json_sync(SETTINGS_FILE, {"leader_open": {o: True for o in ALL_LEADER_ORGS}})
        if not isinstance(settings_data, dict):
            settings_data = {}
        if not isinstance(settings_data.get("leader_open"), dict):
            settings_data["leader_open"] = {o: True for o in ALL_LEADER_ORGS}
        leader_open = settings_data["leader_open"]
        leader_open[org] = not bool(leader_open.get(org, True))
        save_json_sync(SETTINGS_FILE, settings_data)

    return web.json_response({"ok": True, "org": org, "open": leader_open[org]})


async def api_admin_thread_mod(request: web.Request):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Неверный запрос"}, status=400)

    thread_id = (body.get("thread_id") or "").strip()
    action = (body.get("action") or "").strip()

    async with IO_LOCK:
        acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
        forum_data = load_json_sync(FORUM_FILE, default_forum_data())
        viewer, _ = get_session_account_sync(request, acc_data)
        if not is_admin_account(viewer):
            return web.json_response({"ok": False, "error": "Доступ запрещён"}, status=403)

        threads = forum_data.get("threads", [])
        target = next((t for t in threads if t.get("id") == thread_id), None)
        if not target:
            return web.json_response({"ok": False, "error": "Тема не найдена"})

        if action == "pin":
            target["pinned"] = not bool(target.get("pinned"))
        elif action == "delete":
            forum_data["threads"] = [t for t in threads if t.get("id") != thread_id]
        else:
            return web.json_response({"ok": False, "error": "Неизвестное действие"})

        save_json_sync(FORUM_FILE, forum_data)

    return web.json_response({"ok": True, "threads": forum_data["threads"]})


async def index_handler(request: web.Request):
    for candidate in (STATIC_DIR / "index.html", Path(__file__).parent / "index.html"):
        if candidate.exists():
            return web.FileResponse(candidate)
    return web.Response(text="Mini App index.html not found", status=404)


def create_web_app() -> web.Application:
    app = web.Application()
    app.router.add_get("/", index_handler)
    app.router.add_get("/miniapp", index_handler)
    app.router.add_get("/miniapp/", index_handler)

    app.router.add_get("/api/boot", api_boot)
    app.router.add_post("/api/auth/register", api_auth_register)
    app.router.add_post("/api/auth/login", api_auth_login)
    app.router.add_post("/api/auth/logout", api_auth_logout)

    app.router.add_get("/api/profile", api_profile_get)
    app.router.add_post("/api/profile/update", api_profile_update)
    app.router.add_post("/api/profile/wall/post", api_profile_wall_post)
    app.router.add_post("/api/profile/wall/delete", api_profile_wall_delete)

    app.router.add_post("/api/threads/create", api_thread_create)
    app.router.add_post("/api/threads/reply", api_thread_reply)
    app.router.add_post("/api/threads/vote", api_thread_vote)

    app.router.add_post("/api/admin/role", api_admin_assign_role)
    app.router.add_post("/api/admin/leader_toggle", api_admin_toggle_leader)
    app.router.add_post("/api/admin/thread_mod", api_admin_thread_mod)

    if STATIC_DIR.exists():
        app.router.add_static("/static/", path=STATIC_DIR, name="static")

    app.router.add_get("/{tail:.*}", index_handler)
    return app


async def main():
    ensure_seed_data_sync()
    logger.info("Запуск форума и бота Sakura Mobile...")

    try:
        await bot.set_my_commands([
            BotCommand(command="start", description="Открыть форум Sakura Mobile"),
        ])
    except Exception as e:
        logger.warning(f"Не удалось задать команды бота: {e}")

    webapp_url = resolve_webapp_url()
    if webapp_url:
        try:
            await bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(
                    text="Forum Sakura",
                    web_app=WebAppInfo(url=webapp_url),
                )
            )
        except Exception as e:
            logger.warning(f"Не удалось обновить MenuButton: {e}")

    web_app = create_web_app()
    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", WEB_PORT)
    await site.start()
    logger.info(f"Веб-сервер форума запущен на 0.0.0.0:{WEB_PORT}")

    try:
        await dp.start_polling(bot, drop_pending_updates=True)
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
  
