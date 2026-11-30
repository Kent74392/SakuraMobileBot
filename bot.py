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
    {"id": "leader", "name": "Лидер", "color": "role-leader"},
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
STAFF_ROLE_IDS = {
    "leader",
    "moderator",
    "admin",
    "gs",
    "zgs",
    "senior_admin",
    "zga",
    "ga",
    "spec_admin",
    "founder",
    "dev",
    "project_team",
}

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
                "tag": "ИНФОРМАЦИЯ",
                "title": "Обновлён форум Sakura Mobile — Сервер #1",
                "author": ADMIN_NICKNAME,
                "author_role": "founder",
                "pinned": True,
                "closed": False,
                "votes": 24,
                "voters": [],
                "created_at": now,
                "posts": [
                    {
                        "id": "p_1",
                        "author": ADMIN_NICKNAME,
                        "author_role": "founder",
                        "text": "Добро пожаловать на форум Sakura Mobile! Здесь вы можете подавать заявки на пост лидера и в организации, писать жалобы и предложения по улучшению, а администрация отвечает прямо в теме (Одобрено / Отказано).",
                        "created_at": now,
                    }
                ],
            },
            {
                "id": "t_rules_1",
                "section": "server_rules",
                "org": None,
                "tag": "ВАЖНО",
                "title": "Общие правила серверов Sakura Mobile",
                "author": ADMIN_NICKNAME,
                "author_role": "ga",
                "pinned": True,
                "closed": True,
                "votes": 18,
                "voters": [],
                "created_at": now,
                "posts": [
                    {
                        "id": "p_2",
                        "author": ADMIN_NICKNAME,
                        "author_role": "ga",
                        "text": "1. Соблюдайте правила RolePlay и уважительное отношение ко всем игрокам.\n2. Запрещены читы, покупка/продажа игровой валюты, обход наказаний и сливы.\n3. Заявки рассматриваются руководством и следящими в темах раздела.",
                        "created_at": now,
                    }
                ],
            },
            {
                "id": "t_leader_1",
                "section": "leader_apps",
                "org": "Правительство области",
                "tag": "ОТКРЫТО",
                "title": "Заявление на пост лидера фракции «Правительство области»",
                "author": ADMIN_NICKNAME,
                "author_role": "gs",
                "pinned": True,
                "closed": False,
                "votes": 14,
                "voters": [],
                "created_at": now,
                "posts": [
                    {
                        "id": "p_3",
                        "author": ADMIN_NICKNAME,
                        "author_role": "gs",
                        "text": "Код подачи:\n1. Ваш Nick_Name:\n2. Игровой уровень:\n3. Суточный онлайн:\n4. Почему именно вы должны занять пост лидера:\n5. Ссылка на ВК / Telegram:",
                        "created_at": now,
                    }
                ],
            },
            {
                "id": "t_sugg_1",
                "section": "suggestions",
                "org": None,
                "tag": "ИДЕЯ",
                "title": "Улучшение фракций и еженедельных отчётов лидеров",
                "author": ADMIN_NICKNAME,
                "author_role": "legend",
                "pinned": False,
                "closed": False,
                "votes": 12,
                "voters": [],
                "created_at": now,
                "posts": [
                    {
                        "id": "p_4",
                        "author": ADMIN_NICKNAME,
                        "author_role": "legend",
                        "text": "Предлагаю добавить больше совместных RP-сценариев и закрепить шаблоны отчётов в разделах гос. организаций и ОПГ.",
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
                    "text": "Профиль руководства проекта Sakura Mobile активирован.",
                    "created_at": now,
                }
            ]
        },
    }


def ensure_seed_data_sync():
    acc_data = load_json_sync(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}, "web_sessions": {}})
    if not isinstance(acc_data, dict):
        acc_data = {"by_nick": {}, "tg_sessions": {}, "web_sessions": {}}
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
        for t in forum_data["threads"]:
            if isinstance(t, dict):
                t.setdefault("closed", False)
                t.setdefault("pinned", False)
                t.setdefault("votes", 0)
                t.setdefault("voters", [])
                t.setdefault("posts", [])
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
    if (acc.get("nickname") or "").lower() == ADMIN_NICKNAME.lower():
        return True
    roles = set(acc.get("roles") or [])
    return bool(roles & {"founder", "admin", "ga", "zga", "senior_admin", "spec_admin"})


def is_staff_account(acc: dict | None) -> bool:
    if not acc:
        return False
    if is_admin_account(acc):
        return True
    roles = set(acc.get("roles") or [])
    return bool(roles & STAFF_ROLE_IDS)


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
        "is_staff": is_staff_account(acc),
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

        all_users_public = []
        for u in acc_data.get("by_nick", {}).values():
            if isinstance(u, dict) and u.get("nickname"):
                roles_ids = u.get("roles") or ["user"]
                all_users_public.append({
                    "nickname": u["nickname"],
                    "roles": [get_role_meta(rid) for rid in roles_ids],
                    "primary_role": get_role_meta(roles_ids[0]),
                    "banner": u.get("banner") or get_role_meta(roles_ids[0])["color"],
                })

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
        if not is_staff_account(viewer):
            ok_cd, rem = check_cooldown_sync(f"create:{cd_hash}")
            if not ok_cd:
                mins = max(1, rem // 60)
                return web.json_response({"ok": False, "error": f"Подождите {mins} мин. перед созданием новой темы"})

        now = datetime.now().isoformat()
        primary_role = (viewer.get("roles") or ["user"])[0]
        default_tags = {
            "news": "ИНФОРМАЦИЯ",
            "suggestions": "ИДЕЯ",
            "server_rules": "ВАЖНО",
            "complaints": "ЖАЛОБА",
            "gos": "ОТКРЫТО",
            "opg": "ОТКРЫТО",
            "leader_apps": "ОТКРЫТО",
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
            "closed": False,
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
        if not is_staff_account(viewer):
            set_cooldown_sync(f"create:{cd_hash}")

    return web.json_response({"ok": True, "thread": new_thread})


async def api_thread_reply(request: web.Request):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Неверный запрос"}, status=400)

    thread_id = (body.get("thread_id") or "").strip()
    text = (body.get("text") or "").strip()
    verdict = (body.get("verdict") or "").strip()  # "", "approved", "rejected"
    reply_to_author = (body.get("reply_to_author") or "").strip()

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

        staff = is_staff_account(viewer)
        if thread.get("closed") and not staff:
            return web.json_response({"ok": False, "error": "Тема закрыта для новых ответов"}, status=403)

        if verdict in ("approved", "rejected") and not staff:
            return web.json_response({"ok": False, "error": "Ставить вердикт «Одобрено / Отказано» могут только администратор или лидер"}, status=403)

        post = {
            "id": f"p_{secrets.token_hex(5)}",
            "author": viewer["nickname"],
            "author_role": (viewer.get("roles") or ["user"])[0],
            "text": text,
            "verdict": verdict if verdict in ("approved", "rejected") else None,
            "reply_to_author": reply_to_author or None,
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
        if not is_staff_account(viewer):
            return web.json_response({"ok": False, "error": "Доступ запрещён"}, status=403)

        threads = forum_data.get("threads", [])
        target = next((t for t in threads if t.get("id") == thread_id), None)
        if not target:
            return web.json_response({"ok": False, "error": "Тема не найдена"})

        if action == "pin":
            target["pinned"] = not bool(target.get("pinned"))
        elif action == "close":
            target["closed"] = not bool(target.get("closed"))
            target["tag"] = "ЗАКРЫТО" if target["closed"] else "ОТКРЫТО"
        elif action == "delete":
            if not is_admin_account(viewer):
                return web.json_response({"ok": False, "error": "Удалять темы может только администратор"}, status=403)
            forum_data["threads"] = [t for t in threads if t.get("id") != thread_id]
        else:
            return web.json_response({"ok": False, "error": "Неизвестное действие"})

        save_json_sync(FORUM_FILE, forum_data)

    return web.json_response({"ok": True, "threads": forum_data["threads"]})


MINIAPP_HTML = r"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <title>Forum Sakura Mobile</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    :root {
      --bg-main: #18161a;
      --bg-panel: #221f26;
      --bg-card: #28242d;
      --bg-card-hover: #302b36;
      --border: #3a3442;
      --text: #f3eff8;
      --text-muted: #a69eb2;
      --accent: #b84dff;
      --accent-2: #8c2be2;
      --accent-soft: rgba(184, 77, 255, 0.16);
      --ok: #2ecc71;
      --err: #ff4d6d;
      --warn: #f59e0b;
    }

    * { box-sizing: border-box; margin: 0; padding: 0; -webkit-tap-highlight-color: transparent; }

    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg-main);
      color: var(--text);
      padding-bottom: 84px;
      line-height: 1.45;
    }

    /* Шапка */
    .topbar {
      position: sticky;
      top: 0;
      z-index: 40;
      background: rgba(28, 25, 32, 0.96);
      backdrop-filter: blur(10px);
      border-bottom: 1px solid var(--border);
      padding: 10px 14px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }

    .brand-wrap {
      display: flex;
      align-items: center;
      gap: 10px;
      cursor: pointer;
    }

    .brand-logo {
      width: 34px;
      height: 34px;
      border-radius: 10px;
      background: linear-gradient(135deg, #d966ff, #7c2ae8);
      display: flex;
      align-items: center;
      justify-content: center;
      font-weight: 900;
      font-size: 18px;
      color: #fff;
      box-shadow: 0 0 14px rgba(184, 77, 255, 0.35);
    }

    .brand-title { font-weight: 800; font-size: 15px; letter-spacing: 0.2px; }
    .brand-sub { font-size: 11px; color: var(--text-muted); }

    .top-actions { display: flex; align-items: center; gap: 8px; }

    .icon-btn {
      background: var(--bg-card);
      border: 1px solid var(--border);
      color: var(--text);
      border-radius: 10px;
      padding: 7px 10px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }

    .icon-btn:active { transform: scale(0.97); }
    .icon-btn.primary {
      background: linear-gradient(90deg, #b84dff, #8e2de2);
      border: none;
      color: #fff;
    }

    /* Контейнер */
    .container { max-width: 780px; margin: 0 auto; padding: 12px 14px; }

    .section-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin: 14px 0 10px;
      gap: 8px;
    }

    .section-title { font-size: 16px; font-weight: 800; }

    .breadcrumb {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
      font-size: 12px;
      color: var(--text-muted);
      margin-bottom: 10px;
    }

    .crumb-link {
      background: var(--bg-card);
      border: 1px solid var(--border);
      color: var(--text);
      border-radius: 8px;
      padding: 4px 9px;
      font-size: 12px;
      cursor: pointer;
    }

    .card {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 13px;
      margin-bottom: 10px;
    }

    .cat-card {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      cursor: pointer;
      transition: 0.15s ease;
    }

    .cat-card:hover { background: var(--bg-card-hover); }

    .cat-left { display: flex; align-items: center; gap: 12px; min-width: 0; }
    .cat-icon {
      width: 40px;
      height: 40px;
      border-radius: 12px;
      background: var(--accent-soft);
      border: 1px solid rgba(184, 77, 255, 0.35);
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 18px;
      flex-shrink: 0;
    }

    .cat-name { font-weight: 700; font-size: 14px; }
    .cat-desc { font-size: 12px; color: var(--text-muted); margin-top: 2px; }
    .cat-meta { text-align: right; font-size: 11px; color: var(--text-muted); flex-shrink: 0; }

    /* Префиксы и плашки ролей (в стиле Матрёшки) */
    .badge {
      display: inline-block;
      font-size: 10px;
      font-weight: 800;
      text-transform: uppercase;
      padding: 2px 7px;
      border-radius: 6px;
      letter-spacing: 0.4px;
      margin-right: 6px;
      vertical-align: middle;
    }

    .tag-info { background: rgba(59, 130, 246, 0.22); color: #93c5fd; border: 1px solid rgba(59, 130, 246, 0.4); }
    .tag-warn { background: rgba(239, 68, 68, 0.22); color: #fca5a5; border: 1px solid rgba(239, 68, 68, 0.45); }
    .tag-open { background: rgba(16, 185, 129, 0.22); color: #6ee7b7; border: 1px solid rgba(16, 185, 129, 0.45); }
    .tag-closed { background: rgba(107, 114, 128, 0.25); color: #d1d5db; border: 1px solid rgba(107, 114, 128, 0.45); }
    .tag-idea { background: rgba(184, 77, 255, 0.22); color: #e9b3ff; border: 1px solid rgba(184, 77, 255, 0.45); }

    .role-pill {
      display: inline-block;
      padding: 3px 10px;
      border-radius: 7px;
      font-size: 11px;
      font-weight: 800;
      letter-spacing: 0.4px;
      text-transform: uppercase;
      color: #fff;
      margin: 2px 4px 2px 0;
    }

    .role-user { background: linear-gradient(90deg, #6366f1, #4f46e5); }
    .role-legend { background: linear-gradient(90deg, #f59e0b, #ea580c); }
    .role-leader { background: linear-gradient(90deg, #eab308, #ca8a04); color: #141216; }
    .role-mod { background: linear-gradient(90deg, #10b981, #059669); }
    .role-admin { background: linear-gradient(90deg, #a855f7, #7e22ce); }
    .role-gs { background: linear-gradient(90deg, #ec4899, #be185d); }
    .role-zgs { background: linear-gradient(90deg, #f472b6, #db2777); }
    .role-senior-admin { background: linear-gradient(90deg, #c084fc, #9333ea); }
    .role-zga { background: linear-gradient(90deg, #38bdf8, #0284c7); }
    .role-ga { background: linear-gradient(90deg, #22d3ee, #0891b2); color: #0e1418; }
    .role-spec { background: linear-gradient(90deg, #fb7185, #e11d48); }
    .role-media { background: linear-gradient(90deg, #fb923c, #ea580c); }
    .role-red { background: linear-gradient(90deg, #ef4444, #991b1b); }

    /* Темы и посты */
    .thread-row { cursor: pointer; transition: 0.15s ease; }
    .thread-row:hover { background: var(--bg-card-hover); }
    .thread-title { font-weight: 700; font-size: 14px; margin-bottom: 5px; }
    .thread-meta { display: flex; justify-content: space-between; align-items: center; font-size: 11px; color: var(--text-muted); gap: 8px; flex-wrap: wrap; }

    .post-box {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 13px;
      margin-bottom: 10px;
    }

    .post-header {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 10px;
      padding-bottom: 10px;
      border-bottom: 1px solid rgba(255, 255, 255, 0.06);
      margin-bottom: 10px;
    }

    .post-author-name { font-weight: 800; font-size: 14px; cursor: pointer; }
    .post-author-name:hover { color: var(--accent); }
    .post-text { white-space: pre-wrap; font-size: 13.5px; word-break: break-word; }

    .verdict-box {
      margin-top: 10px;
      padding: 8px 11px;
      border-radius: 10px;
      font-size: 12px;
      font-weight: 800;
    }
    .verdict-approved { background: rgba(46, 204, 113, 0.16); border: 1px solid rgba(46, 204, 113, 0.45); color: #6ee7b7; }
    .verdict-rejected { background: rgba(255, 77, 109, 0.16); border: 1px solid rgba(255, 77, 109, 0.45); color: #fda4af; }

    /* Профиль */
    .profile-banner {
      height: 110px;
      border-radius: 14px 14px 0 0;
      margin: -13px -13px 12px;
    }

    .stats-grid {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 8px;
      margin-top: 12px;
    }

    .stat-cell {
      background: var(--bg-panel);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 8px;
      text-align: center;
    }

    .stat-num { font-weight: 800; font-size: 15px; color: var(--accent); }
    .stat-lbl { font-size: 10px; color: var(--text-muted); }

    /* Формы */
    input, textarea, select {
      width: 100%;
      background: var(--bg-panel);
      border: 1px solid var(--border);
      color: var(--text);
      border-radius: 10px;
      padding: 10px 12px;
      font-size: 13px;
      margin-bottom: 9px;
      outline: none;
    }

    input:focus, textarea:focus, select:focus { border-color: var(--accent); }
    textarea { min-height: 96px; resize: vertical; }

    .btn {
      width: 100%;
      background: linear-gradient(90deg, #b84dff, #8e2de2);
      border: none;
      color: #fff;
      border-radius: 11px;
      padding: 10px 14px;
      font-weight: 700;
      font-size: 13.5px;
      cursor: pointer;
    }

    .btn.secondary { background: var(--bg-panel); border: 1px solid var(--border); color: var(--text); }
    .btn.small { width: auto; padding: 6px 11px; font-size: 12px; }
    .btn.danger { background: rgba(255, 77, 109, 0.2); border: 1px solid rgba(255, 77, 109, 0.5); color: #fda4af; }
    .btn.ok { background: rgba(46, 204, 113, 0.2); border: 1px solid rgba(46, 204, 113, 0.5); color: #86efac; }

    .row-flex { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }

    /* Нижнее меню */
    .bottom-nav {
      position: fixed;
      bottom: 0;
      left: 0;
      right: 0;
      z-index: 40;
      background: #1d1a22;
      border-top: 1px solid var(--border);
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      padding: 6px 4px;
    }

    .nav-item {
      background: none;
      border: none;
      color: var(--text-muted);
      font-size: 11px;
      font-weight: 700;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 2px;
      padding: 5px 2px;
      cursor: pointer;
    }

    .nav-item.active { color: #d88cff; }

    .toast {
      position: fixed;
      top: 62px;
      left: 50%;
      transform: translateX(-50%);
      z-index: 60;
      background: #2f283a;
      border: 1px solid var(--accent);
      color: #fff;
      padding: 8px 14px;
      border-radius: 10px;
      font-size: 12.5px;
      font-weight: 700;
      display: none;
      box-shadow: 0 8px 24px rgba(0,0,0,0.45);
    }

    .scroll-fabs {
      position: fixed;
      right: 12px;
      bottom: 74px;
      z-index: 35;
      display: flex;
      flex-direction: column;
      gap: 6px;
    }

    .fab {
      width: 34px;
      height: 34px;
      border-radius: 50%;
      background: rgba(42, 36, 51, 0.92);
      border: 1px solid var(--border);
      color: var(--text);
      font-size: 14px;
      cursor: pointer;
    }
  </style>
</head>
<body>
  <div class="topbar">
    <div class="brand-wrap" onclick="goHome()">
      <div class="brand-logo">S</div>
      <div>
        <div class="brand-title">Sakura Mobile</div>
        <div class="brand-sub" id="topUserSub">Гость • Сервер #1</div>
      </div>
    </div>
    <div class="top-actions" id="topActions"></div>
  </div>

  <div class="toast" id="toastBox"></div>

  <div class="container" id="appRoot">Загрузка форума...</div>

  <div class="scroll-fabs">
    <button class="fab" onclick="window.scrollTo({top:0,behavior:'smooth'})" title="Наверх">↑</button>
    <button class="fab" onclick="window.scrollTo({top:document.body.scrollHeight,behavior:'smooth'})" title="Вниз">↓</button>
  </div>

  <nav class="bottom-nav">
    <button class="nav-item active" id="nav-home" onclick="goHome()">🏠<span>Форум</span></button>
    <button class="nav-item" id="nav-leaders" onclick="openSection('leader_apps', null)">👑<span>Лидеры</span></button>
    <button class="nav-item" id="nav-admin" onclick="openAdminTab()">🛡️<span>Админка</span></button>
    <button class="nav-item" id="nav-profile" onclick="openProfileTab()">👤<span>Профиль</span></button>
  </nav>

  <script>
    const tg = window.Telegram && window.Telegram.WebApp ? window.Telegram.WebApp : null;
    if (tg) {
      tg.ready();
      tg.expand();
    }

    const SESSION_KEY = "sakura_forum_session_token";
    let state = {
      booted: false,
      account: null,
      rolesCatalog: [],
      gosOrgs: [],
      opgOrgs: [],
      leaderOpen: {},
      threads: [],
      usersList: [],
      stats: {},
      view: "home", // home | server | section | thread | profile | admin | auth
      activeSection: null,
      activeOrg: null,
      activeThreadId: null,
      profileNick: null,
      replyVerdict: "",
      replyToAuthor: "",
      authMode: "login",
    };

    function getToken() {
      return localStorage.getItem(SESSION_KEY) || "";
    }

    function setToken(t) {
      if (t) localStorage.setItem(SESSION_KEY, t);
      else localStorage.removeItem(SESSION_KEY);
    }

    function showToast(msg, isErr = false) {
      const el = document.getElementById("toastBox");
      el.textContent = msg;
      el.style.borderColor = isErr ? "#ff4d6d" : "#b84dff";
      el.style.display = "block";
      clearTimeout(window._toastTimer);
      window._toastTimer = setTimeout(() => { el.style.display = "none"; }, 2800);
    }

    function esc(str) {
      return String(str || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }

    function formatDate(iso) {
      if (!iso) return "";
      const d = new Date(iso);
      if (isNaN(d.getTime())) return "";
      return d.toLocaleString("ru-RU", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    }

    function roleMeta(roleId) {
      return state.rolesCatalog.find(r => r.id === roleId) || { id: "user", name: "Пользователь", color: "role-user" };
    }

    function renderRolePills(rolesArrOrIds) {
      if (!Array.isArray(rolesArrOrIds) || !rolesArrOrIds.length) {
        return `<span class="role-pill role-user">ПОЛЬЗОВАТЕЛЬ</span>`;
      }
      return rolesArrOrIds.map(item => {
        const meta = typeof item === "string" ? roleMeta(item) : item;
        return `<span class="role-pill ${esc(meta.color || "role-user")}">${esc(meta.name || "Пользователь")}</span>`;
      }).join("");
    }

    function tagClass(tag) {
      const t = (tag || "").toUpperCase();
      if (t.includes("ВАЖНО") || t.includes("ЗАКРЫТО") || t.includes("ЖАЛОБ")) return "tag-warn";
      if (t.includes("ОТКРЫТО")) return "tag-open";
      if (t.includes("ИДЕЯ") || t.includes("ПРЕДЛОЖ")) return "tag-idea";
      return "tag-info";
    }

    async function api(url, method = "GET", body = null) {
      const headers = {
        "Content-Type": "application/json",
        "X-Telegram-Init-Data": tg ? (tg.initData || "") : "",
        "X-Forum-Session": getToken(),
      };
      const opts = { method, headers };
      if (body !== null) opts.body = JSON.stringify(body);
      const res = await fetch(url, opts);
      return await res.json();
    }

    async function bootForum() {
      try {
        const data = await api("/api/boot");
        if (!data.ok) {
          showToast(data.error || "Ошибка загрузки форума", true);
          return;
        }
        state.booted = true;
        state.account = data.account;
        state.rolesCatalog = data.roles_catalog || [];
        state.gosOrgs = data.gos_orgs || [];
        state.opgOrgs = data.opg_orgs || [];
        state.leaderOpen = data.leader_open || {};
        state.threads = data.threads || [];
        state.usersList = data.users_list || [];
        state.stats = data.stats || {};
        renderTopBar();
        render();
      } catch (e) {
        document.getElementById("appRoot").innerHTML = `<div class="card">Ошибка связи с сервером: ${esc(e.message)}</div>`;
      }
    }

    function renderTopBar() {
      const sub = document.getElementById("topUserSub");
      const actions = document.getElementById("topActions");

      if (state.account) {
        sub.textContent = `${state.account.nickname} • ${state.account.primary_role.name}`;
        actions.innerHTML = `
          <button class="icon-btn primary" onclick="openCreateThreadModal()">+ Тема</button>
          <button class="icon-btn" onclick="openProfileTab()">Профиль</button>
        `;
      } else {
        sub.textContent = "Гость • Сервер #1";
        actions.innerHTML = `
          <button class="icon-btn primary" onclick="openAuth('login')">Войти</button>
        `;
      }
    }

    function setNavActive(id) {
      document.querySelectorAll(".nav-item").forEach(el => el.classList.remove("active"));
      const target = document.getElementById(id);
      if (target) target.classList.add("active");
    }

    function goHome() {
      state.view = "home";
      state.activeSection = null;
      state.activeOrg = null;
      state.activeThreadId = null;
      setNavActive("nav-home");
      render();
    }

    function openServerView() {
      state.view = "server";
      state.activeSection = null;
      state.activeOrg = null;
      setNavActive("nav-home");
      render();
    }

    function openSection(section, org = null) {
      state.view = "section";
      state.activeSection = section;
      state.activeOrg = org;
      setNavActive(section === "leader_apps" ? "nav-leaders" : "nav-home");
      render();
    }

    function openThread(threadId) {
      state.view = "thread";
      state.activeThreadId = threadId;
      state.replyVerdict = "";
      state.replyToAuthor = "";
      render();
    }

    async function openProfileTab(nick = null) {
      setNavActive("nav-profile");
      if (!nick && !state.account) {
        openAuth("login");
        return;
      }
      const targetNick = nick || state.account.nickname;
      const res = await api(`/api/profile?nickname=${encodeURIComponent(targetNick)}`);
      if (!res.ok) {
        showToast(res.error || "Профиль не найден", true);
        return;
      }
      state.view = "profile";
      state.profileNick = res.profile.nickname;
      state._viewedProfile = res.profile;
      render();
    }

    function openAdminTab() {
      setNavActive("nav-admin");
      if (!state.account) {
        openAuth("login");
        return;
      }
      if (!state.account.is_staff) {
        showToast("Доступно только администрации и лидерам", true);
        return;
      }
      state.view = "admin";
      render();
    }

    function openAuth(mode = "login") {
      state.view = "auth";
      state.authMode = mode;
      render();
    }

    function openCreateThreadModal(presetSection = null, presetOrg = null) {
      if (!state.account) {
        showToast("Сначала войдите в аккаунт", true);
        openAuth("login");
        return;
      }
      state.view = "create_thread";
      state._presetSection = presetSection || state.activeSection || "suggestions";
      state._presetOrg = presetOrg || state.activeOrg || "";
      render();
    }

    function filteredThreads() {
      return state.threads.filter(t => {
        if (state.activeSection && t.section !== state.activeSection) return false;
        if (state.activeOrg && t.org !== state.activeOrg) return false;
        return true;
      }).sort((a, b) => {
        if (Boolean(b.pinned) !== Boolean(a.pinned)) return b.pinned ? 1 : -1;
        return new Date(b.created_at) - new Date(a.created_at);
      });
    }

    function render() {
      const root = document.getElementById("appRoot");
      if (state.view === "home") root.innerHTML = renderHome();
      else if (state.view === "server") root.innerHTML = renderServer();
      else if (state.view === "section") root.innerHTML = renderSection();
      else if (state.view === "thread") root.innerHTML = renderThread();
      else if (state.view === "profile") root.innerHTML = renderProfile();
      else if (state.view === "admin") root.innerHTML = renderAdmin();
      else if (state.view === "auth") root.innerHTML = renderAuth();
      else if (state.view === "create_thread") root.innerHTML = renderCreateThread();
    }

    function renderHome() {
      const newsCount = state.threads.filter(t => t.section === "news").length;
      const rulesCount = state.threads.filter(t => t.section === "server_rules").length;
      const suggCount = state.threads.filter(t => t.section === "suggestions").length;

      return `
        <div class="section-head">
          <div class="section-title">Главная • Sakura Mobile</div>
          ${state.account ? `<button class="btn small" onclick="openCreateThreadModal()">+ Создать тему</button>` : ""}
        </div>

        <div class="card cat-card" onclick="openSection('news')">
          <div class="cat-left">
            <div class="cat-icon">📢</div>
            <div>
              <div class="cat-name">Новости проекта</div>
              <div class="cat-desc">Обновления, события и объявления администрации</div>
            </div>
          </div>
          <div class="cat-meta">Тем: <b>${newsCount}</b></div>
        </div>

        <div class="card cat-card" onclick="openSection('server_rules')">
          <div class="cat-left">
            <div class="cat-icon">📜</div>
            <div>
              <div class="cat-name">Правила серверов</div>
              <div class="cat-desc">Регламент игрового процесса, гос. структур и ОПГ</div>
            </div>
          </div>
          <div class="cat-meta">Тем: <b>${rulesCount}</b></div>
        </div>

        <div class="card cat-card" onclick="openSection('suggestions')">
          <div class="cat-left">
            <div class="cat-icon">💡</div>
            <div>
              <div class="cat-name">Предложения по улучшению</div>
              <div class="cat-desc">Идеи игроков для развития Sakura Mobile</div>
            </div>
          </div>
          <div class="cat-meta">Тем: <b>${suggCount}</b></div>
        </div>

        <div class="section-head">
          <div class="section-title">Игровые сервера</div>
        </div>

        <div class="card cat-card" onclick="openServerView()">
          <div class="cat-left">
            <div class="cat-icon">🌸</div>
            <div>
              <div class="cat-name">Sakura Mobile — Сервер #1</div>
              <div class="cat-desc">Жалобы, Гос. организации, ОПГ, Заявления на пост лидера</div>
            </div>
          </div>
          <div class="cat-meta">Тем: <b>${state.threads.length}</b><br/>Аккаунтов: <b>${state.stats.registered_accounts || 0}</b></div>
        </div>
      `;
    }

    function renderServer() {
      return `
        <div class="breadcrumb">
          <button class="crumb-link" onclick="goHome()">Главная</button>
          <span>/</span>
          <span>Sakura Mobile — Сервер #1</span>
        </div>

        <div class="section-title" style="margin-bottom:10px;">Разделы • Сервер #1</div>

        <div class="card cat-card" onclick="openSection('complaints')">
          <div class="cat-left">
            <div class="cat-icon">⚖️</div>
            <div>
              <div class="cat-name">Жалобы</div>
              <div class="cat-desc">Жалобы на игроков, лидеров, администрацию и обжалования</div>
            </div>
          </div>
          <div class="cat-meta">Тем: <b>${state.threads.filter(t => t.section === "complaints").length}</b></div>
        </div>

        <div class="card cat-card" onclick="openSection('leader_apps')">
          <div class="cat-left">
            <div class="cat-icon">👑</div>
            <div>
              <div class="cat-name">Заявления на пост лидера</div>
              <div class="cat-desc">Подача заявок на лидерство гос. фракций и ОПГ</div>
            </div>
          </div>
          <div class="cat-meta">Тем: <b>${state.threads.filter(t => t.section === "leader_apps").length}</b></div>
        </div>

        <div class="section-title" style="margin:14px 0 8px;">Государственные организации</div>
        ${state.gosOrgs.map(org => {
          const cnt = state.threads.filter(t => t.section === "gos" && t.org === org).length;
          return `
            <div class="card cat-card" onclick="openSection('gos', '${esc(org)}')">
              <div class="cat-left">
                <div class="cat-icon">🏛️</div>
                <div>
                  <div class="cat-name">${esc(org)}</div>
                  <div class="cat-desc">Заявления на должности, отчёты, жалобы на сотрудников</div>
                </div>
              </div>
              <div class="cat-meta">Тем: <b>${cnt}</b></div>
            </div>
          `;
        }).join("")}

        <div class="section-title" style="margin:14px 0 8px;">Нелегальные организации (ОПГ)</div>
        ${state.opgOrgs.map(org => {
          const cnt = state.threads.filter(t => t.section === "opg" && t.org === org).length;
          return `
            <div class="card cat-card" onclick="openSection('opg', '${esc(org)}')">
              <div class="cat-left">
                <div class="cat-icon">🔥</div>
                <div>
                  <div class="cat-name">${esc(org)}</div>
                  <div class="cat-desc">Заявления в фракцию, капты и отчёты</div>
                </div>
              </div>
              <div class="cat-meta">Тем: <b>${cnt}</b></div>
            </div>
          `;
        }).join("")}
      `;
    }

    function sectionTitleText() {
      const map = {
        news: "Новости проекта",
        server_rules: "Правила серверов",
        suggestions: "Предложения по улучшению",
        complaints: "Жалобы",
        leader_apps: "Заявления на пост лидера",
        gos: "Государственные организации",
        opg: "Нелегальные организации (ОПГ)",
      };
      const base = map[state.activeSection] || "Раздел";
      return state.activeOrg ? `${base} • ${state.activeOrg}` : base;
    }

    function renderSection() {
      const list = filteredThreads();
      const canCreateHere = !(state.activeSection === "news" || state.activeSection === "server_rules") || (state.account && state.account.is_admin);

      return `
        <div class="breadcrumb">
          <button class="crumb-link" onclick="goHome()">Главная</button>
          <span>/</span>
          <button class="crumb-link" onclick="openServerView()">Сервер #1</button>
          <span>/</span>
          <span>${esc(sectionTitleText())}</span>
        </div>

        <div class="section-head">
          <div class="section-title">${esc(sectionTitleText())}</div>
          ${canCreateHere ? `<button class="btn small" onclick="openCreateThreadModal('${esc(state.activeSection)}', '${esc(state.activeOrg || "")}')">+ Создать тему</button>` : ""}
        </div>

        ${state.activeSection === "leader_apps" ? `
          <div class="card" style="margin-bottom:12px;">
            <div style="font-weight:700;font-size:13px;margin-bottom:8px;">Статус набора на посты лидеров:</div>
            <div class="row-flex">
              ${[...state.gosOrgs, ...state.opgOrgs].map(org => {
                const isOpen = state.leaderOpen[org] !== false;
                return `<span class="badge ${isOpen ? "tag-open" : "tag-closed"}">${esc(org)}: ${isOpen ? "ОТКРЫТО" : "ЗАКРЫТО"}</span>`;
              }).join("")}
            </div>
          </div>
        ` : ""}

        ${list.length ? list.map(t => {
          const repliesCount = Math.max(0, (t.posts || []).length - 1);
          return `
            <div class="card thread-row" onclick="openThread('${esc(t.id)}')">
              <div class="thread-title">
                ${t.pinned ? `<span class="badge tag-warn">ЗАКРЕПЛЕНО</span>` : ""}
                <span class="badge ${tagClass(t.tag)}">${esc(t.tag || "ТЕМА")}</span>
                ${esc(t.title)}
              </div>
              <div class="thread-meta">
                <span>Автор: <b>${esc(t.author)}</b> • ${formatDate(t.created_at)}</span>
                <span>👍 <b>${t.votes || 0}</b> • 💬 <b>${repliesCount}</b></span>
              </div>
            </div>
          `;
        }).join("") : `<div class="card">В этом разделе пока нет тем. Нажмите «+ Создать тему», чтобы открыть первую.</div>`}
      `;
    }

    function renderThread() {
      const t = state.threads.find(x => x.id === state.activeThreadId);
      if (!t) return `<div class="card">Тема не найдена. <button class="btn small" onclick="goHome()">На главную</button></div>`;

      const isStaff = !!(state.account && state.account.is_staff);
      const isAdmin = !!(state.account && state.account.is_admin);
      const posts = t.posts || [];

      return `
        <div class="breadcrumb">
          <button class="crumb-link" onclick="goHome()">Главная</button>
          <span>/</span>
          <button class="crumb-link" onclick="openSection('${esc(t.section)}', '${esc(t.org || "")}')">К разделу</button>
        </div>

        <div class="card">
          <div class="thread-title" style="font-size:16px;">
            ${t.pinned ? `<span class="badge tag-warn">ЗАКРЕПЛЕНО</span>` : ""}
            <span class="badge ${tagClass(t.tag)}">${esc(t.tag || "ТЕМА")}</span>
            ${esc(t.title)}
          </div>
          <div class="thread-meta" style="margin-top:8px;">
            <span>Создал: <b>${esc(t.author)}</b> • ${formatDate(t.created_at)}</span>
            <div class="row-flex">
              <button class="icon-btn" onclick="voteThread('${esc(t.id)}', 1)">👍 ${t.votes || 0}</button>
              <button class="icon-btn" onclick="voteThread('${esc(t.id)}', -1)">👎</button>
            </div>
          </div>

          ${isStaff ? `
            <div class="row-flex" style="margin-top:10px;padding-top:10px;border-top:1px solid var(--border);">
              <button class="btn small secondary" onclick="modThread('${esc(t.id)}', 'pin')">${t.pinned ? "Открепить" : "Закрепить"}</button>
              <button class="btn small secondary" onclick="modThread('${esc(t.id)}', 'close')">${t.closed ? "Открыть тему" : "Закрыть тему"}</button>
              ${isAdmin ? `<button class="btn small danger" onclick="modThread('${esc(t.id)}', 'delete')">Удалить тему</button>` : ""}
            </div>
          ` : ""}
        </div>

        ${posts.map((p, idx) => {
          const authorRole = roleMeta(p.author_role);
          let verdictHtml = "";
          if (p.verdict === "approved") {
            verdictHtml = `<div class="verdict-box verdict-approved">✅ ОДОБРЕНО — вердикт вынес ${esc(p.author)}</div>`;
          } else if (p.verdict === "rejected") {
            verdictHtml = `<div class="verdict-box verdict-rejected">❌ ОТКАЗАНО — вердикт вынес ${esc(p.author)}</div>`;
          }

          return `
            <div class="post-box" id="post-${esc(p.id)}">
              <div class="post-header">
                <div>
                  <div class="post-author-name" onclick="openProfileTab('${esc(p.author)}')">${esc(p.author)}</div>
                  <div style="margin-top:4px;">${renderRolePills([authorRole])}</div>
                </div>
                <div style="text-align:right;font-size:11px;color:var(--text-muted);">
                  <div>#${idx + 1}</div>
                  <div>${formatDate(p.created_at)}</div>
                </div>
              </div>
              ${p.reply_to_author ? `<div style="font-size:11px;color:#d88cff;margin-bottom:6px;">↩ Ответ для <b>${esc(p.reply_to_author)}</b></div>` : ""}
              <div class="post-text">${esc(p.text)}</div>
              ${verdictHtml}
              ${state.account ? `
                <div style="margin-top:10px;display:flex;justify-content:flex-end;">
                  <button class="icon-btn" onclick="prepareReplyTo('${esc(p.author)}')">Ответить</button>
                </div>
              ` : ""}
            </div>
          `;
        }).join("")}

        ${state.account ? (!t.closed || isStaff ? `
          <div class="card" id="replyCard">
            <div style="font-weight:700;font-size:14px;margin-bottom:8px;">
              Ответить в теме ${state.replyToAuthor ? `<span style="color:#d88cff;">(для ${esc(state.replyToAuthor)})</span>` : ""}
            </div>

            ${isStaff ? `
              <div class="row-flex" style="margin-bottom:8px;">
                <button class="btn small ${state.replyVerdict === "" ? "primary" : "secondary"}" onclick="setVerdict('')">Обычный ответ</button>
                <button class="btn small ${state.replyVerdict === "approved" ? "ok" : "secondary"}" onclick="setVerdict('approved')">✅ Одобрено</button>
                <button class="btn small ${state.replyVerdict === "rejected" ? "danger" : "secondary"}" onclick="setVerdict('rejected')">❌ Отказано</button>
              </div>
            ` : ""}

            <textarea id="replyInput" placeholder="Напишите ваш ответ или заявление..."></textarea>
            <button class="btn" onclick="submitReply('${esc(t.id)}')">Отправить ответ</button>
          </div>
        ` : `<div class="card">Эта тема закрыта для ответов.</div>`) : `
          <div class="card">Чтобы оставить ответ или заявку, <button class="btn small" onclick="openAuth('login')">Войдите в аккаунт</button></div>
        `}
      `;
    }

    function setVerdict(v) {
      state.replyVerdict = v;
      const inp = document.getElementById("replyInput");
      if (inp && !inp.value.trim()) {
        if (v === "approved") inp.value = "Одобрено. Свяжитесь с руководством для дальнейших инструкций.";
        if (v === "rejected") inp.value = "Отказано. Не выполнены критерии подачи.";
      }
      render();
    }

    function prepareReplyTo(author) {
      state.replyToAuthor = author;
      render();
      const el = document.getElementById("replyInput");
      if (el) {
        if (!el.value.trim()) el.value = `${author}, `;
        el.focus();
        el.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    }

    async function submitReply(threadId) {
      const inp = document.getElementById("replyInput");
      const text = inp ? inp.value.trim() : "";
      if (!text) return showToast("Введите текст ответа", true);

      const res = await api("/api/threads/reply", "POST", {
        thread_id: threadId,
        text,
        verdict: state.replyVerdict,
        reply_to_author: state.replyToAuthor,
      });

      if (!res.ok) return showToast(res.error || "Ошибка отправки", true);

      const idx = state.threads.findIndex(x => x.id === threadId);
      if (idx !== -1 && res.thread) state.threads[idx] = res.thread;
      state.replyVerdict = "";
      state.replyToAuthor = "";
      showToast("Ответ добавлен");
      render();
    }

    async function voteThread(threadId, delta) {
      if (!state.account) return showToast("Войдите в аккаунт для голосования", true);
      const res = await api("/api/threads/vote", "POST", { thread_id: threadId, delta });
      if (!res.ok) return showToast(res.error || "Ошибка голоса", true);
      const t = state.threads.find(x => x.id === threadId);
      if (t) t.votes = res.votes;
      render();
    }

    async function modThread(threadId, action) {
      const res = await api("/api/admin/thread_mod", "POST", { thread_id: threadId, action });
      if (!res.ok) return showToast(res.error || "Ошибка модерации", true);
      state.threads = res.threads || state.threads;
      if (action === "delete") {
        goHome();
      } else {
        showToast("Действие выполнено");
        render();
      }
    }

    function renderProfile() {
      const p = state._viewedProfile;
      if (!p) return `<div class="card">Профиль не загружен.</div>`;
      const st = p.stats || {};
      const wall = p.wall || [];

      return `
        <div class="card">
          <div class="profile-banner ${esc(p.banner || "role-user")}"></div>
          <div style="font-size:18px;font-weight:900;">${esc(p.nickname)}</div>
          <div style="font-size:12px;color:var(--text-muted);margin:3px 0 8px;">${esc(p.status_text || "Игрок Sakura Mobile")}</div>
          <div>${renderRolePills(p.roles)}</div>

          <div class="stats-grid">
            <div class="stat-cell"><div class="stat-num">${st.messages || 0}</div><div class="stat-lbl">Сообщения</div></div>
            <div class="stat-cell"><div class="stat-num">${st.threads || 0}</div><div class="stat-lbl">Темы</div></div>
            <div class="stat-cell"><div class="stat-num">${st.reactions || 0}</div><div class="stat-lbl">Реакции</div></div>
            <div class="stat-cell"><div class="stat-num">${st.points || 0}</div><div class="stat-lbl">Баллы</div></div>
          </div>

          <div style="font-size:11px;color:var(--text-muted);margin-top:10px;">
            Регистрация: ${formatDate(p.created_at)}
          </div>

          ${p.can_manage ? `
            <div style="margin-top:12px;padding-top:12px;border-top:1px solid var(--border);">
              <input id="profStatusInput" type="text" value="${esc(p.status_text || "")}" placeholder="Новый статус профиля..." />
              <select id="profBannerSelect">
                ${state.rolesCatalog.map(r => `<option value="${esc(r.color)}" ${p.banner === r.color ? "selected" : ""}>Баннер: ${esc(r.name)}</option>`).join("")}
              </select>
              <button class="btn small" onclick="saveProfileSettings('${esc(p.nickname)}')">Сохранить профиль</button>
            </div>
          ` : ""}

          ${state.account && state.account.nickname.toLowerCase() === p.nickname.toLowerCase() ? `
            <div style="margin-top:10px;">
              <button class="btn small secondary" onclick="logoutAccount()">Выйти из аккаунта</button>
            </div>
          ` : ""}
        </div>

        <div class="card">
          <div style="font-weight:800;font-size:14px;margin-bottom:8px;">Сообщения профиля (стена)</div>
          ${state.account ? `
            <textarea id="wallInput" style="min-height:70px;" placeholder="Написать сообщение на стене..."></textarea>
            <button class="btn small" style="margin-bottom:12px;" onclick="postWall('${esc(p.nickname)}')">Опубликовать</button>
          ` : ""}

          ${wall.length ? wall.map(w => `
            <div style="padding:10px;border-radius:10px;background:var(--bg-panel);border:1px solid var(--border);margin-bottom:8px;">
              <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:4px;">
                <b>${esc(w.author)}</b>
                <span style="color:var(--text-muted);">${formatDate(w.created_at)}</span>
              </div>
              <div style="font-size:13px;white-space:pre-wrap;">${esc(w.text)}</div>
            </div>
          `).join("") : `<div style="font-size:12px;color:var(--text-muted);">Сообщений профиля пока нет.</div>`}
        </div>
      `;
    }

    async function saveProfileSettings(nick) {
      const status_text = document.getElementById("profStatusInput").value;
      const banner = document.getElementById("profBannerSelect").value;
      const res = await api("/api/profile/update", "POST", { nickname: nick, status_text, banner });
      if (!res.ok) return showToast(res.error || "Ошибка сохранения", true);
      state._viewedProfile = res.profile;
      if (state.account && state.account.nickname.toLowerCase() === nick.toLowerCase()) {
        state.account = res.profile;
        renderTopBar();
      }
      showToast("Профиль обновлён");
      render();
    }

    async function postWall(nick) {
      const inp = document.getElementById("wallInput");
      const text = inp ? inp.value.trim() : "";
      if (!text) return showToast("Введите текст сообщения", true);
      const res = await api("/api/profile/wall/post", "POST", { nickname: nick, text });
      if (!res.ok) return showToast(res.error || "Ошибка публикации", true);
      showToast("Сообщение опубликовано");
      await openProfileTab(nick);
    }

    function renderAdmin() {
      const allOrgs = [...state.gosOrgs, ...state.opgOrgs];
      return `
        <div class="section-title" style="margin-bottom:10px;">Панель управления • Sakura Mobile</div>

        ${state.account.is_admin ? `
          <div class="card">
            <div style="font-weight:800;font-size:14px;margin-bottom:8px;">Выдача и снятие ролей</div>
            <select id="admTargetNick">
              ${state.usersList.map(u => `<option value="${esc(u.nickname)}">${esc(u.nickname)}</option>`).join("")}
            </select>
            <select id="admRoleId">
              ${state.rolesCatalog.map(r => `<option value="${esc(r.id)}">${esc(r.name)}</option>`).join("")}
            </select>
            <select id="admRoleMode">
              <option value="set_primary">Сделать основной ролью</option>
              <option value="add">Добавить роль</option>
              <option value="remove">Снять роль</option>
            </select>
            <button class="btn" onclick="submitRoleChange()">Применить роль</button>
          </div>

          <div class="card">
            <div style="font-weight:800;font-size:14px;margin-bottom:8px;">Набор на посты лидеров фракций</div>
            ${allOrgs.map(org => {
              const isOpen = state.leaderOpen[org] !== false;
              return `
                <div style="display:flex;justify-content:space-between;align-items:center;padding:7px 0;border-bottom:1px solid rgba(255,255,255,0.05);">
                  <span style="font-size:13px;font-weight:600;">${esc(org)}</span>
                  <button class="btn small ${isOpen ? "ok" : "danger"}" onclick="toggleLeader('${esc(org)}')">
                    ${isOpen ? "Открыто" : "Закрыто"}
                  </button>
                </div>
              `;
            }).join("")}
          </div>
        ` : `<div class="card">У вас есть права модератора/лидера для ответов с вердиктом «Одобрено / Отказано», закрепления и закрытия тем.</div>`}
      `;
    }

    async function submitRoleChange() {
      const nickname = document.getElementById("admTargetNick").value;
      const role_id = document.getElementById("admRoleId").value;
      const mode = document.getElementById("admRoleMode").value;
      const res = await api("/api/admin/role", "POST", { nickname, role_id, mode });
      if (!res.ok) return showToast(res.error || "Ошибка выдачи роли", true);
      showToast(`Роль обновлена для ${nickname}`);
      await bootForum();
      openAdminTab();
    }

    async function toggleLeader(org) {
      const res = await api("/api/admin/leader_toggle", "POST", { org });
      if (!res.ok) return showToast(res.error || "Ошибка", true);
      state.leaderOpen[org] = res.open;
      showToast(`${org}: ${res.open ? "набор открыт" : "набор закрыт"}`);
      render();
    }

    function renderCreateThread() {
      const allOrgs = [...state.gosOrgs, ...state.opgOrgs];
      return `
        <div class="breadcrumb">
          <button class="crumb-link" onclick="goHome()">Главная</button>
          <span>/</span>
          <span>Создание темы</span>
        </div>

        <div class="card">
          <div style="font-weight:800;font-size:15px;margin-bottom:10px;">Новая тема на форуме</div>
          <label style="font-size:12px;color:var(--text-muted);">Раздел</label>
          <select id="newThreadSection">
            <option value="suggestions" ${state._presetSection === "suggestions" ? "selected" : ""}>Предложения по улучшению</option>
            <option value="complaints" ${state._presetSection === "complaints" ? "selected" : ""}>Жалобы</option>
            <option value="leader_apps" ${state._presetSection === "leader_apps" ? "selected" : ""}>Заявления на пост лидера</option>
            <option value="gos" ${state._presetSection === "gos" ? "selected" : ""}>Государственные организации</option>
            <option value="opg" ${state._presetSection === "opg" ? "selected" : ""}>Нелегальные организации (ОПГ)</option>
            ${state.account && state.account.is_admin ? `
              <option value="news" ${state._presetSection === "news" ? "selected" : ""}>Новости проекта</option>
              <option value="server_rules" ${state._presetSection === "server_rules" ? "selected" : ""}>Правила серверов</option>
            ` : ""}
          </select>

          <label style="font-size:12px;color:var(--text-muted);">Организация (если нужно)</label>
          <select id="newThreadOrg">
            <option value="">Без привязки к организации</option>
            ${allOrgs.map(o => `<option value="${esc(o)}" ${state._presetOrg === o ? "selected" : ""}>${esc(o)}</option>`).join("")}
          </select>

          <input id="newThreadTitle" type="text" placeholder="Заголовок темы (например: Заявление на пост лидера Армии)" />
          <input id="newThreadTag" type="text" placeholder="Префикс (например: ОТКРЫТО, ЗАЯВКА, ИДЕЯ)" />
          <textarea id="newThreadText" placeholder="Введите текст темы или код подачи заявки..."></textarea>
          <button class="btn" onclick="submitNewThread()">Опубликовать тему</button>
        </div>
      `;
    }

    async function submitNewThread() {
      const section = document.getElementById("newThreadSection").value;
      const org = document.getElementById("newThreadOrg").value;
      const title = document.getElementById("newThreadTitle").value.trim();
      const tag = document.getElementById("newThreadTag").value.trim();
      const text = document.getElementById("newThreadText").value.trim();

      const res = await api("/api/threads/create", "POST", { section, org, title, tag, text });
      if (!res.ok) return showToast(res.error || "Ошибка создания темы", true);
      showToast("Тема опубликована");
      await bootForum();
      openThread(res.thread.id);
    }

    function renderAuth() {
      const isReg = state.authMode === "register";
      return `
        <div class="card">
          <div style="font-weight:800;font-size:16px;margin-bottom:8px;">
            ${isReg ? "Регистрация на форуме" : "Вход в аккаунт Sakura Mobile"}
          </div>
          <div style="font-size:12px;color:var(--text-muted);margin-bottom:10px;">
            Используйте ваш игровой Nick_Name и пароль.
          </div>

          <input id="authNick" type="text" placeholder="Nick_Name (например: Rustam_Shakurow)" />
          <input id="authPass" type="password" placeholder="Пароль" />

          <button class="btn" style="margin-bottom:8px;" onclick="submitAuth('${isReg ? "register" : "login"}')">
            ${isReg ? "Зарегистрироваться" : "Войти"}
          </button>
          <button class="btn secondary" onclick="openAuth('${isReg ? "login" : "register"}')">
            ${isReg ? "Уже есть аккаунт — Войти" : "Нет аккаунта — Регистрация"}
          </button>
        </div>
      `;
    }

    async function submitAuth(mode) {
      const nickname = document.getElementById("authNick").value.trim();
      const password = document.getElementById("authPass").value;
      const res = await api(`/api/auth/${mode}`, "POST", { nickname, password });
      if (!res.ok) return showToast(res.error || "Ошибка авторизации", true);
      if (res.session_token) setToken(res.session_token);
      showToast(mode === "register" ? "Аккаунт создан" : "Вы вошли в аккаунт");
      await bootForum();
      goHome();
    }

    async function logoutAccount() {
      await api("/api/auth/logout", "POST", {});
      setToken("");
      state.account = null;
      renderTopBar();
      goHome();
    }

    bootForum();
  </script>
</body>
</html>
"""


async def index_handler(request: web.Request):
    return web.Response(text=MINIAPP_HTML, content_type="text/html", charset="utf-8")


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
