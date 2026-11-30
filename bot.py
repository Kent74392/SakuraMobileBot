import os
import json
import logging
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qsl, quote

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    BotCommand,
    MenuButtonWebApp,
    WebAppInfo,
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from dotenv import load_dotenv
from aiohttp import web

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = 8307576276

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не найден!")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# ==================== ДАННЫЕ ====================
DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)

APPLICATIONS_FILE = DATA_DIR / "applications.json"
USERS_FILE = DATA_DIR / "users.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
BANS_FILE = DATA_DIR / "bans.json"
COOLDOWNS_FILE = DATA_DIR / "cooldowns.json"
LEADERS_LIST_FILE = DATA_DIR / "leaders_list.json"
ACCOUNTS_FILE = DATA_DIR / "accounts.json"

COOLDOWN_HOURS = 2

GOS_ORGS = [
    "Правительство",
    "МВД",
    "ФСБ",
    "Городская больница",
    "Армия России",
    "ГТРК Ритм",
]

OPG_ORGS = [
    "ОПГ Тамбовское",
    "ОПГ Спартак",
    "ОПГ Оффники",
]

ALL_LEADER_ORGS = GOS_ORGS + OPG_ORGS

DEFAULT_LEADERS_LIST = {
    "gos": [
        {"org": "Правительство области", "nick": "None", "term": "хх.хх.2026 - хх.хх.2026", "warns": "В: [0/3] | П: [0/3] | Л: [0/3]"},
        {"org": "Армия России", "nick": "None", "term": "хх.хх.2026 - хх.хх.2026", "warns": "В: [0/3] | П: [0/3] | Л: [0/3]"},
        {"org": "Городская Больница", "nick": "None", "term": "хх.хх.2026 - хх.хх.2026", "warns": "В: [0/3] | П: [0/3] | Л: [0/3]"},
        {"org": "СМИ", "nick": "None", "term": "хх.хх.2026 - хх.хх.2026", "warns": "В: [0/3] | П: [0/3] | Л: [0/3]"},
        {"org": "МВД", "nick": "None", "term": "хх.хх.2026 - хх.хх.2026", "warns": "В: [0/3] | П: [0/3] | Л: [0/3]"},
        {"org": "ФСБ", "nick": "None", "term": "хх.хх.2026 - хх.хх.2026", "warns": "В: [0/3] | П: [0/3] | Л: [0/3]"},
        {"org": "МЧС", "nick": "None", "term": "хх.хх.2026 - хх.хх.2026", "warns": "В: [0/3] | П: [0/3] | Л: [0/3]"},
    ],
    "opg": [
        {"org": "ОПГ Тамбов", "nick": "None", "term": "хх.хх.2026 - хх.хх.2026", "warns": "В: [0/3] | П: [0/3] | Л: [0/3]"},
        {"org": "ОПГ Якудза", "nick": "None", "term": "хх.хх.2026 - хх.хх.2026", "warns": "В: [0/3] | П: [0/3] | Л: [0/3]"},
        {"org": "ОПГ Джокеры", "nick": "None", "term": "хх.хх.2026 - хх.хх.2026", "warns": "В: [0/3] | П: [0/3] | Л: [0/3]"},
    ]
}


def load_json(path: Path, default):
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default
    return default


def save_json(path: Path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_accounts():
    data = load_json(ACCOUNTS_FILE, {"by_nick": {}, "tg_sessions": {}})
    if "by_nick" not in data:
        data["by_nick"] = {}
    if "tg_sessions" not in data:
        data["tg_sessions"] = {}
    return data


def save_accounts(data):
    save_json(ACCOUNTS_FILE, data)


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    if not salt:
        salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000).hex()
    return salt, digest


def verify_password(password: str, salt: str, expected_digest: str) -> bool:
    _, calc = hash_password(password, salt)
    return hmac.compare_digest(calc, expected_digest)


def get_applications():
    default = {"admin": [], "media": [], "leader": [], "helper": [], "complaint": []}
    data = load_json(APPLICATIONS_FILE, default)
    for k in default:
        if k not in data or not isinstance(data[k], list):
            data[k] = []
    return data


def save_applications(data):
    save_json(APPLICATIONS_FILE, data)


def get_users():
    return load_json(USERS_FILE, [])


def save_users(data):
    save_json(USERS_FILE, data)


def get_leaders_list():
    return load_json(LEADERS_LIST_FILE, DEFAULT_LEADERS_LIST)


def get_settings():
    default = {
        "admin": True,
        "media": False,
        "helper": True,
        "complaint": True,
        "leader": {org: False for org in ALL_LEADER_ORGS},
    }
    data = load_json(SETTINGS_FILE, default)
    if "helper" not in data:
        data["helper"] = True
    if "complaint" not in data:
        data["complaint"] = True
    if "leader" not in data or not isinstance(data.get("leader"), dict):
        data["leader"] = {org: False for org in ALL_LEADER_ORGS}
    else:
        for org in ALL_LEADER_ORGS:
            if org not in data["leader"]:
                data["leader"][org] = False
    return data


def save_settings(data):
    save_json(SETTINGS_FILE, data)


def get_bans():
    return load_json(BANS_FILE, {})


def save_bans(data):
    save_json(BANS_FILE, data)


def get_cooldowns():
    return load_json(COOLDOWNS_FILE, {})


def save_cooldowns(data):
    save_json(COOLDOWNS_FILE, data)


def get_cooldown_key(user_id: int, position: str, org: str | None = None) -> str:
    if position == "leader" and org:
        return f"{user_id}:leader:{org}"
    return f"{user_id}:{position}"


def check_cooldown(user_id: int, position: str, org: str | None = None) -> tuple[bool, int]:
    if position == "complaint":
        return True, 0
    cooldowns = get_cooldowns()
    key = get_cooldown_key(user_id, position, org)
    last = cooldowns.get(key)
    if not last:
        return True, 0
    last_dt = datetime.fromisoformat(last)
    elapsed = datetime.now() - last_dt
    if elapsed >= timedelta(hours=COOLDOWN_HOURS):
        return True, 0
    remaining = timedelta(hours=COOLDOWN_HOURS) - elapsed
    return False, int(remaining.total_seconds())


def set_cooldown(user_id: int, position: str, org: str | None = None):
    if position == "complaint":
        return
    cooldowns = get_cooldowns()
    key = get_cooldown_key(user_id, position, org)
    cooldowns[key] = datetime.now().isoformat()
    save_cooldowns(cooldowns)


def is_banned(user_id: int) -> bool:
    bans = get_bans()
    ban = bans.get(str(user_id))
    if not ban:
        return False
    if ban.get("until") is None:
        return True
    until = datetime.fromisoformat(ban["until"])
    if datetime.now() > until:
        del bans[str(user_id)]
        save_bans(bans)
        return False
    return True


def add_user(user_id: int, username: str | None, full_name: str) -> bool:
    users = get_users()
    for u in users:
        if u["id"] == user_id:
            u["username"] = username
            u["full_name"] = full_name
            save_users(users)
            return False
    users.append({
        "id": user_id,
        "username": username,
        "full_name": full_name,
        "joined": datetime.now().isoformat(),
    })
    save_users(users)
    return True


async def update_bot_profile():
    try:
        count = len(get_users())
        short = f"Пользователей: {count} | Подача заявлений Sakura Mobile"
        full = (
            f"Бот подачи заявлений на посты проекта Sakura Mobile.\n"
            f"Всего пользователей: {count}"
        )
        await bot.set_my_short_description(short_description=short)
        await bot.set_my_description(description=full)
    except Exception as e:
        logger.error(f"Не удалось обновить описание бота: {e}")


# ==================== СОСТОЯНИЯ ====================
class ApplicationForm(StatesGroup):
    waiting_application = State()


class AdminStates(StatesGroup):
    waiting_ban_username = State()
    waiting_ban_days = State()
    waiting_unban_username = State()


# ==================== КЛАВИАТУРЫ ====================
def get_main_keyboard(is_admin: bool = False) -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="👑 Лидер", callback_data="apply_leader"),
            InlineKeyboardButton(text="🛡 Администратор", callback_data="apply_admin"),
        ],
        [
            InlineKeyboardButton(text="🌸 Игровой помощник", callback_data="apply_helper"),
            InlineKeyboardButton(text="📸 Медиа-админ", callback_data="apply_media"),
        ],
        [
            InlineKeyboardButton(text="⚠️ Жалоба на админа", callback_data="apply_complaint"),
            InlineKeyboardButton(text="📊 Статус заявок", callback_data="view_open_status"),
        ],
    ]
    if is_admin:
        buttons.append([InlineKeyboardButton(text="⚙️ Панель управления", callback_data="admin_panel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_leader_orgs_keyboard() -> InlineKeyboardMarkup:
    buttons = []
    row = []
    for org in ALL_LEADER_ORGS:
        row.append(InlineKeyboardButton(text=org, callback_data=f"leader_org:{org}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_continue_back_keyboard(continue_data: str, back_data: str = "back_to_main") -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➡️ Продолжить", callback_data=continue_data)],
        [InlineKeyboardButton(text="◀️ Назад", callback_data=back_data)],
    ])


def get_form_back_keyboard(back_data: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад", callback_data=back_data)],
    ])


def get_admin_panel_keyboard() -> InlineKeyboardMarkup:
    settings = get_settings()
    admin_status = "Открыто" if settings.get("admin") else "Закрыто"
    media_status = "Открыто" if settings.get("media") else "Закрыто"
    helper_status = "Открыто" if settings.get("helper") else "Закрыто"
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📋 Заявки Лидер", callback_data="admin_view_leader"),
            InlineKeyboardButton(text="📋 Заявки Админ", callback_data="view_apps_admin"),
        ],
        [
            InlineKeyboardButton(text="📋 Заявки Саппорт", callback_data="view_apps_helper"),
            InlineKeyboardButton(text="📋 Заявки Медиа", callback_data="view_apps_media"),
        ],
        [
            InlineKeyboardButton(text="⚠️ Жалобы на адм", callback_data="view_apps_complaint"),
            InlineKeyboardButton(text="👑 Набор Лидеров", callback_data="admin_leader_toggle_menu"),
        ],
        [
            InlineKeyboardButton(text=f"Админка: {admin_status}", callback_data="toggle_admin"),
            InlineKeyboardButton(text=f"Саппорт: {helper_status}", callback_data="toggle_helper"),
        ],
        [
            InlineKeyboardButton(text=f"Медиа: {media_status}", callback_data="toggle_media"),
        ],
        [
            InlineKeyboardButton(text="🚫 Забанить", callback_data="ban_user"),
            InlineKeyboardButton(text="✅ Разбанить", callback_data="unban_user"),
        ],
        [InlineKeyboardButton(text="◀️ Закрыть панель", callback_data="close_panel")],
    ])


def get_leader_toggle_keyboard() -> InlineKeyboardMarkup:
    settings = get_settings()
    leader_settings = settings.get("leader", {})
    buttons = []
    row = []
    for org in ALL_LEADER_ORGS:
        status = "🟢" if leader_settings.get(org) else "🔴"
        row.append(InlineKeyboardButton(text=f"{status} {org}", callback_data=f"toggle_leader_org:{org}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="◀️ Назад в панель", callback_data="admin_panel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_admin_leader_view_keyboard() -> InlineKeyboardMarkup:
    buttons = []
    row = []
    for org in ALL_LEADER_ORGS:
        row.append(InlineKeyboardButton(text=org, callback_data=f"view_leader_org:{org}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton(text="📋 Все заявки на Лидера", callback_data="view_apps_leader_all")])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_panel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_position_label(position: str, org: str | None = None) -> str:
    if position == "leader" and org:
        return f"Лидера ({org})"
    return {
        "admin": "Администратора",
        "media": "Медиа-админа",
        "leader": "Лидера",
        "helper": "Игрового помощника",
        "complaint": "Жалобу на администрацию",
    }.get(position, position)


def get_app_action_keyboard(
    app_id: str,
    position: str,
    user_id: int | None = None,
    username: str | None = None,
    org: str | None = None,
) -> InlineKeyboardMarkup:
    buttons = [
        [
            InlineKeyboardButton(text="✅ Одобрить", callback_data=f"approve:{position}:{app_id}"),
            InlineKeyboardButton(text="❌ Отказать", callback_data=f"reject:{position}:{app_id}"),
        ]
    ]
    pos_name = get_position_label(position, org)

    if position == "complaint":
        template = "Привет, твоя жалоба на администрацию была рассмотрена."
    else:
        template = (
            f"Привет, ты прошёл отбор на пост {pos_name}.\n"
            f"Заходи пока что в эту группу — (ссылка будет позже).\n"
            f"Дату и время обзвона сообщу скоро."
        )

    if username:
        url = f"https://t.me/{username}?text={quote(template)}"
        buttons.append([InlineKeyboardButton(text="✉️ Написать игроку", url=url)])
    elif user_id:
        buttons.append([InlineKeyboardButton(text="✉️ Написать игроку", url=f"tg://user?id={user_id}")])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


# ==================== ТЕКСТЫ ====================
def get_start_text(full_name: str) -> str:
    return (
        f"<b>Привет, {full_name}!</b>\n\n"
        f"<b>Рады видеть тебя на проекте Sakura Mobile.</b>\n\n"
        f"Здесь ты можешь подать заявление на посты, отправить жалобу или открыть <b>Sakura App</b>:\n"
        f"• <b>Лидера</b>\n"
        f"• <b>Администратора</b>\n"
        f"• <b>Игрового помощника (Саппорта)</b>\n"
        f"• <b>Медиа-админа</b>\n"
        f"• <b>Жалобу на администрацию</b>\n\n"
        f"<b>Выбери нужный раздел ниже:</b>"
    )


ADMIN_INFO_TEXT = (
    "<blockquote><b>В данном разделе вы можете подать заявку на пост Администратора проекта Sakura Mobile.</b></blockquote>\n\n"
    "<blockquote><b>Всего 3 этапа отбора:\n"
    "1. Ваше заявление\n"
    "2. Прохождение обзвона\n"
    "3. Согласование вашей кандидатуры с руководством проекта</b></blockquote>\n\n"
    "<blockquote><b>Критерии для подачи заявления:\n"
    "1. Возраст 14+ лет (есть исключения)\n"
    "2. Адекватность и грамотность\n"
    "3. Знания правил сервера и администрации\n"
    "4. Ориентирование по местности / GPS\n"
    "5. Наличие 3+ уровня в игре\n"
    "6. Возможность отыгрывать игровую норму в день\n"
    "7. В соц. сетях вы не должны быть подписаны на паблики/беседы/группы, которые наносят репутационный вред проекту или занимаются продажей/покупкой игровой валюты/ценностей</b></blockquote>\n\n"
    "<b>Sakura Mobile</b>"
)

HELPER_INFO_TEXT = (
    "<blockquote><b>Заявка на пост Игрового помощника (Саппорта)</b>\n\n"
    "Внимание! Перед подачей заявления внимательно ознакомьтесь со всеми правилами сервера!\n\n"
    "Критерии:\n"
    "1. Возраст 15+ (Есть исключение до 14)\n"
    "2. Адекватность и грамотность\n"
    "3. Знать термины RolePlay\n"
    "4. Знать команды мода и сам мод в целом\n"
    "5. Знать правила сервера\n"
    "6. Иметь 5-й игровой уровень и выше\n"
    "7. Суточный онлайн 2+ часов\n"
    "8. Не иметь за последний месяц варнов/банов\n"
    "9. Не иметь серьёзных причин наказаний за последнее время (оск.адм/упом.родных)\n"
    "10. Скриншот статистики и истории наказаний не должен быть сделан позднее 3-х дней\n\n"
    "ПРИМЕЧАНИЕ: Саппорт — это не простая должность, у него есть свои обязанности. Если Вы не уверены, что готовы уделять должности время и силы — не пишите заявку.</blockquote>"
)

COMPLAINT_INFO_TEXT = (
    "<blockquote><b>Жалоба на администрацию Sakura Mobile</b>\n\n"
    "Примечание:\n"
    "1. Если с момента выдачи наказания прошло более 7-ми дней — жалоба рассмотрению не подлежит (исключения возможны).\n"
    "2. Фрапс более 2-ух минут и без тайм-кода — не подлежит рассмотрению.\n"
    "3. Ваша жалоба рассматривается не позднее 24-х часов, в ином случае она автоматически одобряется (бывают исключения).\n"
    "4. ГА/зГА должны предоставлять док-ва нарушения игрока в обрезанном формате, чтобы было видно само нарушение.</blockquote>"
)

LEADER_INFO_TEXT = (
    "<blockquote><b>Заявка на пост лидера {org}\n\n"
    "Требования:\n"
    "• Адекватность, сдержанность, грамотная письменная речь;\n"
    "• Стабильно отыгрывать норму лидера (Не менее 2 часов);\n"
    "• Отсутствие серьезных наказаний за последний месяц (варны / баны);\n"
    "• Наличие телеграмм с рабочим микрофоном;\n"
    "• Иметь 3+ игровой уровень (Обязательно);\n"
    "• Реальный возраст 14 лет (Есть исключения);\n"
    "• Знание правил и обязанностей лидеров, RP отыгровки и RP терминов</b></blockquote>"
)


def get_form_text(position: str) -> str:
    if position == "admin":
        return (
            "<b>Заполните заявление и отправьте его сюда в чат:</b>\n\n"
            "<code>"
            "1. Ваш игровой никнейм:\n"
            "2. Игровой уровень:\n"
            "3. Ваш возраст:\n"
            "4. Ваш часовой пояс:\n"
            "5. Ознакомлены ли вы с правилами проекта?:\n"
            "6. Ознакомлены ли вы с правилами Администрации?:\n"
            "7. Готовы ли выполнять суточную норму администрации?:"
            "</code>\n\n"
            "<b>Просто скопируйте шаблон, заполните и отправьте одним сообщением.</b>"
        )
    elif position == "helper":
        return (
            "<b>Заполните заявление и отправьте его сюда в чат:</b>\n\n"
            "<code>"
            "IC Информация\n"
            "1. Ваш ник-нейм:\n"
            "2. Игровой уровень:\n"
            "3. Скриншот статистики (ссылка):\n"
            "4. Скриншот истории наказаний (ссылка):\n"
            "5. Имелись ли баны/варны:\n"
            "6. Имелись ли лидерки (если да, какие):\n"
            "7. Скриншот истории смены ник-нейма (ссылка):\n\n"
            "OOC Информация\n"
            "8. Ваше имя:\n"
            "9. Подробная информация о вас в жизни:\n"
            "10. Реальный возраст:\n"
            "11. Суточный онлайн:\n"
            "12. Страна/Город проживания:\n"
            "13. Ссылка на страницу VK:\n"
            "14. Логин Дискорд:"
            "</code>\n\n"
            "<b>Просто скопируйте шаблон, заполните и отправьте одним сообщением.</b>"
        )
    elif position == "complaint":
        return (
            "<b>Заполните жалобу по форме и отправьте одним сообщением:</b>\n\n"
            "<code>"
            "1. Ваш Nick_Name:\n"
            "2. Nick_Name администратора:\n"
            "3. Дата выдачи/получения наказания:\n"
            "4. Суть жалобы:\n"
            "5. Доказательства (ссылка на скрин/видео):"
            "</code>"
        )
    elif position == "media":
        return (
            "<b>Заполните заявление и отправьте его сюда в чат:</b>\n\n"
            "<code>"
            "1. Ваш игровой никнейм:\n"
            "2. Игровой уровень:\n"
            "3. Ваш возраст:\n"
            "4. Ваш часовой пояс:\n"
            "5. Ознакомлены ли вы с правилами проекта?:\n"
            "6. Ознакомлены ли вы с правилами Медиа-администратора?:\n"
            "7. Готовы ли выполнять суточную норму Медиа-администратора?:"
            "</code>\n\n"
            "<b>Просто скопируйте шаблон, заполните и отправьте одним сообщением.</b>"
        )
    elif position == "leader":
        return (
            "<b>Заполните заявление и отправьте его сюда в чат:</b>\n\n"
            "<code>"
            "1. Ваш никнейм:\n"
            "2. Игровой уровень:\n"
            "3. Имелись ли Варны / Баны?:\n"
            "4. Ваше имя:\n"
            "5. Ваш возраст:\n"
            "6. Ваш часовой пояс:\n"
            "7. Ваши улучшения:\n"
            "8. Были ли ранее лидером на нашем проекте?:\n"
            "9. Ваш средний суточный онлайн:\n"
            "10. Ссылка на ваш аккаунт телеграмм:"
            "</code>\n\n"
            "<b>Просто скопируйте шаблон, заполните и отправьте одним сообщением.</b>"
        )
    return "<b>Форма не найдена</b>"


def get_open_status_text() -> str:
    settings = get_settings()
    admin_status = "Открыто" if settings.get("admin") else "Закрыто"
    helper_status = "Открыто" if settings.get("helper") else "Закрыто"
    media_status = "Открыто" if settings.get("media") else "Закрыто"
    leader = settings.get("leader", {})

    lines = [
        "<blockquote><b>Заявления на пост Администратора — " + admin_status + "\n"
        "Заявления на пост Игрового помощника — " + helper_status + "\n"
        "Заявления на пост Медиа-администратора — " + media_status + "</b></blockquote>\n\n",
        "<blockquote><b>Государственные организации:</b>\n",
    ]
    for org in GOS_ORGS:
        st = "Открыто" if leader.get(org) else "Закрыто"
        lines.append(f"<b>{org} — {st}</b>\n")
    lines.append("</blockquote>\n\n<blockquote><b>ОПГ:</b>\n")
    for org in OPG_ORGS:
        st = "Открыто" if leader.get(org) else "Закрыто"
        lines.append(f"<b>{org} — {st}</b>\n")
    lines.append("</blockquote>")

    return "".join(lines)


CLOSED_TEXT = (
    "<b>К сожалению, на данный пост заявки на данный момент закрыты.</b>\n"
    "<b>Мы сообщим при открытии набора.</b>"
)

SUCCESS_TEXT = (
    "<b>✅ Заявление успешно отправлено!</b>\n\n"
    "<b>Ожидайте ответа от старшей администрации проекта.</b>\n"
    "<b>Обычно рассмотрение занимает некоторое время.</b>\n"
    "<b>В случае успешного прохождения отбора вы будете приглашены в группу для дальнейшего прохождения обзвона.</b>"
)


async def broadcast_open(position_name: str):
    users = get_users()
    text = (
        f"<b>📢 Всем привет!</b>\n\n"
        f"<b>У нас для вас хорошие новости — открыты заявки на пост {position_name}!</b>\n\n"
        f"<b>Подать заявку можно прямо в этом боте или в Sakura App.</b>"
    )
    for u in users:
        try:
            await bot.send_message(u["id"], text)
        except Exception:
            pass


# ==================== ХЕНДЛЕРЫ ====================
@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    user = message.from_user
    if is_banned(user.id):
        await message.answer("<b>Вы заблокированы в этом боте.</b>")
        return
    is_new = add_user(user.id, user.username, user.full_name or "Без имени")
    if is_new:
        await update_bot_profile()
    full_name = user.full_name or user.username or "Игрок"
    is_admin = user.id == ADMIN_ID
    await message.answer(get_start_text(full_name), reply_markup=get_main_keyboard(is_admin))


@dp.callback_query(F.data == "back_to_main")
async def back_to_main(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = callback.from_user
    full_name = user.full_name or user.username or "Игрок"
    is_admin = user.id == ADMIN_ID
    await callback.message.edit_text(get_start_text(full_name), reply_markup=get_main_keyboard(is_admin))
    await callback.answer()


@dp.callback_query(F.data == "view_open_status")
async def view_open_status(callback: CallbackQuery):
    text_msg = get_open_status_text()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
    ])
    await callback.message.edit_text(text_msg, reply_markup=kb)
    await callback.answer()


@dp.callback_query(F.data == "ignore")
async def ignore_cb(callback: CallbackQuery):
    await callback.answer()


@dp.callback_query(F.data == "apply_admin")
async def apply_admin(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    settings = get_settings()
    if not settings.get("admin", True):
        await callback.message.edit_text(CLOSED_TEXT, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
        ]))
        await callback.answer()
        return
    await callback.message.edit_text(ADMIN_INFO_TEXT, reply_markup=get_continue_back_keyboard("continue_admin"))
    await callback.answer()


@dp.callback_query(F.data == "continue_admin")
async def continue_admin(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ApplicationForm.waiting_application)
    await state.update_data(position="admin", org=None)
    await callback.message.edit_text(get_form_text("admin"), reply_markup=get_form_back_keyboard("apply_admin"))
    await callback.answer()


@dp.callback_query(F.data == "apply_helper")
async def apply_helper(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    settings = get_settings()
    if not settings.get("helper", True):
        await callback.message.edit_text(CLOSED_TEXT, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
        ]))
        await callback.answer()
        return
    await callback.message.edit_text(HELPER_INFO_TEXT, reply_markup=get_continue_back_keyboard("continue_helper"))
    await callback.answer()


@dp.callback_query(F.data == "continue_helper")
async def continue_helper(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ApplicationForm.waiting_application)
    await state.update_data(position="helper", org=None)
    await callback.message.edit_text(get_form_text("helper"), reply_markup=get_form_back_keyboard("apply_helper"))
    await callback.answer()


@dp.callback_query(F.data == "apply_complaint")
async def apply_complaint(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(COMPLAINT_INFO_TEXT, reply_markup=get_continue_back_keyboard("continue_complaint"))
    await callback.answer()


@dp.callback_query(F.data == "continue_complaint")
async def continue_complaint(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ApplicationForm.waiting_application)
    await state.update_data(position="complaint", org=None)
    await callback.message.edit_text(get_form_text("complaint"), reply_markup=get_form_back_keyboard("apply_complaint"))
    await callback.answer()


@dp.callback_query(F.data == "apply_media")
async def apply_media(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    settings = get_settings()
    if not settings.get("media", False):
        await callback.message.edit_text(CLOSED_TEXT, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
        ]))
        await callback.answer()
        return
    text = (
        "<blockquote><b>В данном разделе вы можете подать заявку на пост Медиа-администратора проекта Sakura Mobile.</b></blockquote>\n\n"
        "<b>Подробные требования будут добавлены позже.</b>"
    )
    await callback.message.edit_text(text, reply_markup=get_continue_back_keyboard("continue_media"))
    await callback.answer()


@dp.callback_query(F.data == "continue_media")
async def continue_media(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ApplicationForm.waiting_application)
    await state.update_data(position="media", org=None)
    await callback.message.edit_text(get_form_text("media"), reply_markup=get_form_back_keyboard("apply_media"))
    await callback.answer()


@dp.callback_query(F.data == "apply_leader")
async def apply_leader(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    settings = get_settings()
    leader_settings = settings.get("leader", {})
    any_open = any(leader_settings.get(org, False) for org in ALL_LEADER_ORGS)
    if not any_open:
        await callback.message.edit_text(
            CLOSED_TEXT,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
            ])
        )
        await callback.answer()
        return
    await callback.message.edit_text(
        "<b>Выберите организацию, на которую хотите подать заявку:</b>",
        reply_markup=get_leader_orgs_keyboard()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("leader_org:"))
async def leader_org_selected(callback: CallbackQuery, state: FSMContext):
    org = callback.data.split(":", 1)[1]
    settings = get_settings()
    leader_settings = settings.get("leader", {})
    if not leader_settings.get(org, False):
        await callback.message.edit_text(CLOSED_TEXT, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="apply_leader")]
        ]))
        await callback.answer()
        return
    text = LEADER_INFO_TEXT.format(org=org)
    await callback.message.edit_text(
        text,
        reply_markup=get_continue_back_keyboard(f"continue_leader:{org}", "apply_leader")
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("continue_leader:"))
async def continue_leader(callback: CallbackQuery, state: FSMContext):
    org = callback.data.split(":", 1)[1]
    await state.set_state(ApplicationForm.waiting_application)
    await state.update_data(position="leader", org=org)
    await callback.message.edit_text(
        get_form_text("leader"),
        reply_markup=get_form_back_keyboard(f"leader_org:{org}")
    )
    await callback.answer()


@dp.message(ApplicationForm.waiting_application)
async def process_application(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("<b>Пожалуйста, отправьте текстовое заявление.</b>")
        return
    user = message.from_user
    if is_banned(user.id):
        await message.answer("<b>Вы заблокированы в этом боте.</b>")
        await state.clear()
        return
    data = await state.get_data()
    position = data.get("position", "admin")
    org = data.get("org")

    can_apply, remaining_sec = check_cooldown(user.id, position, org)
    if not can_apply:
        hours = remaining_sec // 3600
        minutes = (remaining_sec % 3600) // 60
        time_str = f"{hours} ч. {minutes} мин." if hours > 0 else f"{minutes} мин."
        pos_label = get_position_label(position, org)
        await message.answer(
            f"<b>⏳ Вы уже подавали заявку на {pos_label}.</b>\n"
            f"<b>Повторная подача будет доступна через {time_str}.</b>"
        )
        await state.clear()
        return

    apps = get_applications()
    app_id = f"{user.id}_{int(datetime.now().timestamp())}"
    application = {
        "id": app_id,
        "user_id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "text": message.text,
        "date": datetime.now().isoformat(),
        "status": "pending",
        "org": org,
        "source": "bot",
    }
    if position not in apps:
        apps[position] = []
    apps[position].append(application)
    save_applications(apps)
    set_cooldown(user.id, position, org)

    if position == "complaint":
        await message.answer("<b>✅ Ваша жалоба отправлена на рассмотрение руководству сервера!</b>")
    else:
        await message.answer(SUCCESS_TEXT)
    await state.clear()

    pos_name = get_position_label(position, org)
    username_str = f"@{user.username}" if user.username else "нет юзера"
    header = "⚠️ Новая жалоба на администрацию" if position == "complaint" else f"📩 Новая заявка на {pos_name}"
    notify = (
        f"<b>{header}</b>\n\n"
        f"<b>От:</b> {user.full_name} ({username_str})\n"
        f"<b>ID:</b> <code>{user.id}</code>\n\n"
        f"<b>Текст:</b>\n"
        f"<b>{message.text}</b>"
    )
    try:
        await bot.send_message(
            ADMIN_ID,
            notify,
            reply_markup=get_app_action_keyboard(app_id, position, user.id, user.username, org),
        )
    except Exception as e:
        logger.error(f"Не удалось уведомить админа: {e}")


@dp.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("<b>Действие отменено. Нажми /start чтобы начать заново.</b>")


@dp.message(Command("panel"))
async def cmd_panel(message: Message, state: FSMContext):
    await state.clear()
    if message.from_user.id != ADMIN_ID:
        await message.answer("<b>Нет доступа.</b>")
        return
    await message.answer(
        "<b>⚙️ Панель управления Sakura Mobile</b>\n\nВыберите действие:",
        reply_markup=get_admin_panel_keyboard()
    )


@dp.callback_query(F.data == "admin_panel")
async def admin_panel(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    await callback.message.edit_text(
        "<b>⚙️ Панель управления Sakura Mobile</b>\n\nВыберите действие:",
        reply_markup=get_admin_panel_keyboard()
    )
    await callback.answer()


@dp.callback_query(F.data == "close_panel")
async def close_panel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = callback.from_user
    full_name = user.full_name or user.username or "Игрок"
    await callback.message.edit_text(get_start_text(full_name), reply_markup=get_main_keyboard(True))
    await callback.answer()


@dp.callback_query(F.data == "admin_view_leader")
async def admin_view_leader(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    await callback.message.edit_text(
        "<b>📋 Заявки на Лидера — выберите организацию:</b>",
        reply_markup=get_admin_leader_view_keyboard()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("view_leader_org:"))
async def view_leader_org(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    org = callback.data.split(":", 1)[1]
    apps = get_applications()
    leader_apps = [a for a in apps.get("leader", []) if a.get("status") == "pending" and a.get("org") == org]
    if not leader_apps:
        await callback.answer(f"Нет активных заявок на {org}", show_alert=True)
        return
    await callback.message.answer(f"<b>📋 Заявки на Лидера ({org}) — {len(leader_apps)} шт.:</b>")
    for app in leader_apps:
        username_str = f"@{app['username']}" if app.get("username") else "нет юзера"
        text = (
            f"<b>Заявка ID:</b> <code>{app['id']}</code>\n"
            f"<b>От:</b> {app.get('full_name', '—')} ({username_str})\n"
            f"<b>User ID:</b> <code>{app['user_id']}</code>\n"
            f"<b>Организация:</b> {org}\n"
            f"<b>Дата:</b> {app.get('date', '—')[:19].replace('T', ' ')}\n\n"
            f"<b>Текст заявления:</b>\n<b>{app['text']}</b>"
        )
        await callback.message.answer(
            text,
            reply_markup=get_app_action_keyboard(app["id"], "leader", app.get("user_id"), app.get("username"), app.get("org")),
        )
    await callback.answer()


@dp.callback_query(F.data == "view_apps_leader_all")
async def view_apps_leader_all(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    apps = get_applications()
    leader_apps = [a for a in apps.get("leader", []) if a.get("status") == "pending"]
    if not leader_apps:
        await callback.answer("Нет активных заявок на Лидера", show_alert=True)
        return
    await callback.message.answer(f"<b>📋 Все заявки на Лидера — {len(leader_apps)} шт.:</b>")
    for app in leader_apps:
        username_str = f"@{app['username']}" if app.get("username") else "нет юзера"
        org = app.get("org", "—")
        text = (
            f"<b>Заявка ID:</b> <code>{app['id']}</code>\n"
            f"<b>От:</b> {app.get('full_name', '—')} ({username_str})\n"
            f"<b>User ID:</b> <code>{app['user_id']}</code>\n"
            f"<b>Организация:</b> {org}\n"
            f"<b>Дата:</b> {app.get('date', '—')[:19].replace('T', ' ')}\n\n"
            f"<b>Текст заявления:</b>\n<b>{app['text']}</b>"
        )
        await callback.message.answer(
            text,
            reply_markup=get_app_action_keyboard(app["id"], "leader", app.get("user_id"), app.get("username"), app.get("org")),
        )
    await callback.answer()


@dp.callback_query(F.data.in_({"view_apps_admin", "view_apps_media", "view_apps_helper", "view_apps_complaint"}))
async def view_apps_simple(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    position = callback.data.replace("view_apps_", "")
    apps = get_applications()
    pos_apps = [a for a in apps.get(position, []) if a.get("status") == "pending"]
    pos_names = {
        "admin": "Администратора",
        "media": "Медиа-админа",
        "helper": "Игрового помощника",
        "complaint": "Жалобы на администрацию",
    }
    if not pos_apps:
        await callback.answer(f"Нет активных: {pos_names[position]}", show_alert=True)
        return
    await callback.message.answer(f"<b>📋 {pos_names[position]} — {len(pos_apps)} шт.:</b>")
    for app in pos_apps:
        username_str = f"@{app['username']}" if app.get("username") else "нет юзера"
        text = (
            f"<b>ID:</b> <code>{app['id']}</code>\n"
            f"<b>От:</b> {app.get('full_name', '—')} ({username_str})\n"
            f"<b>User ID:</b> <code>{app['user_id']}</code>\n"
            f"<b>Дата:</b> {app.get('date', '—')[:19].replace('T', ' ')}\n\n"
            f"<b>Текст:</b>\n<b>{app['text']}</b>"
        )
        await callback.message.answer(
            text,
            reply_markup=get_app_action_keyboard(app["id"], position, app.get("user_id"), app.get("username"), app.get("org")),
        )
    await callback.answer()


@dp.callback_query(F.data.startswith("approve:") | F.data.startswith("reject:"))
async def process_decision(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    parts = callback.data.split(":")
    action = parts[0]
    position = parts[1]
    app_id = parts[2]
    apps = get_applications()
    position_apps = apps.get(position, [])
    app = next((a for a in position_apps if a["id"] == app_id), None)
    if not app or app.get("status") != "pending":
        await callback.answer("Заявка не найдена или уже обработана.", show_alert=True)
        return
    org = app.get("org")
    pos_name = get_position_label(position, org)

    if action == "approve":
        app["status"] = "approved"
        if position == "complaint":
            user_text = "<b>Привет!</b>\n\n<b>Твоя жалоба на администрацию была рассмотрена и одобрена.</b>"
        else:
            user_text = (
                f"<b>Привет!</b>\n\n"
                f"<b>Ты прошёл отбор на пост {pos_name}.</b>\n"
                f"<b>Ожидай, с тобой свяжется старшая Администрация сервера для дальнейшего прохождения обзвона.</b>"
            )
        admin_note = "✅ <b>Одобрено</b>."
    else:
        app["status"] = "rejected"
        if position == "complaint":
            user_text = "<b>Привет!</b>\n\n<b>Твоя жалоба на администрацию была рассмотрена. Отказано.</b>"
        else:
            user_text = (
                f"<b>Привет!</b>\n\n"
                f"<b>Твоя заявка на {pos_name} не соответствует критериям.</b>\n"
                f"<b>Отказано. Попробуй в следующий раз подать новую заявку.</b>"
            )
        admin_note = "❌ <b>Отклонено</b>."

    save_applications(apps)

    try:
        await bot.send_message(app["user_id"], user_text)
    except Exception as e:
        logger.error(f"Не удалось отправить сообщение пользователю: {e}")
        admin_note += "\n⚠️ Не удалось отправить сообщение пользователю."

    new_text = callback.message.html_text + f"\n\n{admin_note}"
    kb = None
    if action == "approve":
        only_write = []
        if app.get("username"):
            template = (
                "Привет, твоя жалоба рассмотрена."
                if position == "complaint"
                else f"Привет, ты прошёл отбор на пост {pos_name}.\nЗаходи пока что в эту группу — (ссылка будет позже).\nДату и время обзвона сообщу скоро."
            )
            url = f"https://t.me/{app['username']}?text={quote(template)}"
            only_write = [[InlineKeyboardButton(text="✉️ Написать игроку", url=url)]]
        elif app.get("user_id"):
            only_write = [[InlineKeyboardButton(text="✉️ Написать игроку", url=f"tg://user?id={app['user_id']}")]]
        kb = InlineKeyboardMarkup(inline_keyboard=only_write) if only_write else None

    try:
        await callback.message.edit_text(new_text, reply_markup=kb)
    except Exception:
        await callback.message.answer(admin_note)
    await callback.answer("Готово!")


@dp.callback_query(F.data == "toggle_admin")
async def toggle_admin(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    settings = get_settings()
    settings["admin"] = not settings.get("admin", True)
    save_settings(settings)
    if settings["admin"]:
        await broadcast_open("Администратора")
        await callback.answer("Набор на Администратора открыт + рассылка", show_alert=True)
    else:
        await callback.answer("Набор на Администратора закрыт", show_alert=True)
    await callback.message.edit_reply_markup(reply_markup=get_admin_panel_keyboard())


@dp.callback_query(F.data == "toggle_helper")
async def toggle_helper(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    settings = get_settings()
    settings["helper"] = not settings.get("helper", True)
    save_settings(settings)
    if settings["helper"]:
        await broadcast_open("Игрового помощника")
        await callback.answer("Набор на Саппорта открыт + рассылка", show_alert=True)
    else:
        await callback.answer("Набор на Саппорта закрыт", show_alert=True)
    await callback.message.edit_reply_markup(reply_markup=get_admin_panel_keyboard())


@dp.callback_query(F.data == "toggle_media")
async def toggle_media(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    settings = get_settings()
    settings["media"] = not settings.get("media", False)
    save_settings(settings)
    if settings["media"]:
        await broadcast_open("Медиа-администратора")
        await callback.answer("Набор на Медиа открыт + рассылка", show_alert=True)
    else:
        await callback.answer("Набор на Медиа закрыт", show_alert=True)
    await callback.message.edit_reply_markup(reply_markup=get_admin_panel_keyboard())


@dp.callback_query(F.data == "admin_leader_toggle_menu")
async def admin_leader_toggle_menu(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    await callback.message.edit_text(
        "<b>👑 Управление набором на Лидера</b>\n\n"
        "Нажми на организацию, чтобы открыть/закрыть набор.\n"
        "При открытии всем уйдёт уведомление.",
        reply_markup=get_leader_toggle_keyboard()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("toggle_leader_org:"))
async def toggle_leader_org(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        return
    org = callback.data.split(":", 1)[1]
    settings = get_settings()
    if "leader" not in settings or not isinstance(settings["leader"], dict):
        settings["leader"] = {o: False for o in ALL_LEADER_ORGS}
    current = settings["leader"].get(org, False)
    settings["leader"][org] = not current
    save_settings(settings)
    if settings["leader"][org]:
        await broadcast_open(f"Лидера ({org})")
        await callback.answer(f"Набор на {org} открыт + рассылка", show_alert=True)
    else:
        await callback.answer(f"Набор на {org} закрыт", show_alert=True)
    await callback.message.edit_reply_markup(reply_markup=get_leader_toggle_keyboard())


@dp.callback_query(F.data == "ban_user")
async def ban_user_start(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    await state.set_state(AdminStates.waiting_ban_username)
    await callback.message.answer(
        "<b>🚫 Бан пользователя</b>\n\nОтправь юзернейм (без @) или ID.\n/cancel — отмена."
    )
    await callback.answer()


@dp.message(AdminStates.waiting_ban_username)
async def ban_username_received(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    text = message.text.strip().lstrip("@")
    await state.update_data(ban_target=text)
    await state.set_state(AdminStates.waiting_ban_days)
    await message.answer(
        f"<b>Цель:</b> {text}\n\nОтправь количество дней бана.\nИли 0 / перм для перманентного.\n/cancel — отмена."
    )


@dp.message(AdminStates.waiting_ban_days)
async def ban_days_received(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    data = await state.get_data()
    target = data.get("ban_target")
    days_text = message.text.strip().lower()
    if days_text in ("0", "перм", "perm", "permanent", "навсегда"):
        until = None
        days_str = "навсегда"
    else:
        try:
            days = int(days_text)
            if days <= 0:
                raise ValueError
            until = (datetime.now() + timedelta(days=days)).isoformat()
            days_str = f"{days} дн."
        except ValueError:
            await message.answer("<b>Некорректное число. Попробуй ещё раз или /cancel</b>")
            return
    user_id = None
    username = None
    users = get_users()
    if target.isdigit():
        user_id = int(target)
        for u in users:
            if u["id"] == user_id:
                username = u.get("username")
                break
    else:
        for u in users:
            if u.get("username") and u["username"].lower() == target.lower():
                user_id = u["id"]
                username = u["username"]
                break
    if not user_id:
        await message.answer(f"<b>Пользователь «{target}» не найден. Он должен хотя бы раз написать /start.</b>")
        await state.clear()
        return
    bans = get_bans()
    bans[str(user_id)] = {"username": username, "until": until, "date": datetime.now().isoformat()}
    save_bans(bans)
    await message.answer(f"<b>✅ Забанен</b>\nID: <code>{user_id}</code>\nЮзер: @{username or '—'}\nСрок: {days_str}")
    await state.clear()
    try:
        await bot.send_message(user_id, "<b>Вы были заблокированы в боте Sakura Mobile.</b>")
    except Exception:
        pass


@dp.callback_query(F.data == "unban_user")
async def unban_user_start(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    await state.set_state(AdminStates.waiting_unban_username)
    await callback.message.answer("<b>✅ Разбан</b>\n\nОтправь юзернейм (без @) или ID.\n/cancel — отмена.")
    await callback.answer()


@dp.message(AdminStates.waiting_unban_username)
async def unban_username_received(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    target = message.text.strip().lstrip("@")
    bans = get_bans()
    users = get_users()
    user_id = None
    if target.isdigit():
        user_id = target
    else:
        for u in users:
            if u.get("username") and u["username"].lower() == target.lower():
                user_id = str(u["id"])
                break
        if not user_id:
            for uid, info in bans.items():
                if info.get("username") and info["username"].lower() == target.lower():
                    user_id = uid
                    break
    if not user_id or user_id not in bans:
        await message.answer(f"<b>Пользователь «{target}» не найден в банах.</b>")
        await state.clear()
        return
    del bans[user_id]
    save_bans(bans)
    await message.answer(f"<b>✅ Пользователь <code>{user_id}</code> разбанен.</b>")
    await state.clear()
    try:
        await bot.send_message(int(user_id), "<b>Вы были разблокированы в боте Sakura Mobile.</b>")
    except Exception:
        pass


# ==================== MINI APP (Web & Auth API) ====================
STATIC_DIR = Path(__file__).parent / "static" / "miniapp"
WEB_PORT = int(os.getenv("PORT", os.getenv("WEB_PORT", "3000")))
WEBAPP_URL = os.getenv("WEBAPP_URL", "").rstrip("/")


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
        return json.loads(parsed.get("user", "{}"))
    except Exception as e:
        logger.error(f"initData validate error: {e}")
        return None


def get_logged_in_account(request: web.Request) -> tuple[dict | None, int | None]:
    """Возвращает (аккаунт_dict, tg_user_id_если_есть)."""
    init_data = request.headers.get("X-Telegram-Init-Data", "")
    tg_user = validate_init_data(init_data)
    tg_id = int(tg_user["id"]) if tg_user and tg_user.get("id") else None

    accounts = get_accounts()
    if tg_id is not None:
        nick = accounts["tg_sessions"].get(str(tg_id))
        if nick and nick.lower() in accounts["by_nick"]:
            return accounts["by_nick"][nick.lower()], tg_id
    return None, tg_id


async def api_auth_me(request: web.Request):
    acc, tg_id = get_logged_in_account(request)
    if acc:
        return web.json_response({
            "logged_in": True,
            "nickname": acc["nickname"],
            "created_at": acc.get("created_at", ""),
            "tg_id": tg_id,
        })
    return web.json_response({"logged_in": False, "nickname": None, "tg_id": tg_id})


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

    accounts = get_accounts()
    key = nickname.lower()
    if key in accounts["by_nick"]:
        return web.json_response({"ok": False, "error": "Такой Nickname уже зарегистрирован"})

    salt, digest = hash_password(password)
    account = {
        "nickname": nickname,
        "salt": salt,
        "password_hash": digest,
        "tg_id": tg_id,
        "created_at": datetime.now().isoformat(),
    }
    accounts["by_nick"][key] = account
    if tg_id is not None:
        accounts["tg_sessions"][str(tg_id)] = nickname
    save_accounts(accounts)

    return web.json_response({"ok": True, "nickname": nickname})


async def api_auth_login(request: web.Request):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Неверный формат запроса"}, status=400)

    nickname = (body.get("nickname") or "").strip()
    password = body.get("password") or ""

    accounts = get_accounts()
    acc = accounts["by_nick"].get(nickname.lower())
    if not acc or not verify_password(password, acc["salt"], acc["password_hash"]):
        return web.json_response({"ok": False, "error": "Неверный Nickname или пароль"})

    init_data = request.headers.get("X-Telegram-Init-Data", "")
    tg_user = validate_init_data(init_data)
    tg_id = int(tg_user["id"]) if tg_user and tg_user.get("id") else None
    if tg_id is not None:
        acc["tg_id"] = tg_id
        accounts["tg_sessions"][str(tg_id)] = acc["nickname"]
        save_accounts(accounts)

    return web.json_response({"ok": True, "nickname": acc["nickname"]})


async def api_auth_logout(request: web.Request):
    init_data = request.headers.get("X-Telegram-Init-Data", "")
    tg_user = validate_init_data(init_data)
    if tg_user and tg_user.get("id"):
        tg_id = str(int(tg_user["id"]))
        accounts = get_accounts()
        if tg_id in accounts["tg_sessions"]:
            del accounts["tg_sessions"][tg_id]
            save_accounts(accounts)
    return web.json_response({"ok": True})


async def api_status(request: web.Request):
    settings = get_settings()
    apps = get_applications()
    users = get_users()
    total_apps = sum(len(v) for v in apps.values() if isinstance(v, list))
    return web.json_response({
        "admin": bool(settings.get("admin")),
        "media": bool(settings.get("media")),
        "helper": bool(settings.get("helper")),
        "complaint": bool(settings.get("complaint", True)),
        "leader": settings.get("leader", {}),
        "leaders_list": get_leaders_list(),
        "stats": {
            "users": len(users),
            "apps": total_apps,
            "admin_id": ADMIN_ID,
        },
    })


async def api_my_apps(request: web.Request):
    acc, tg_id = get_logged_in_account(request)
    apps = get_applications()
    result = []
    for pos, items in apps.items():
        if not isinstance(items, list):
            continue
        for item in items:
            match_tg = tg_id is not None and int(item.get("user_id", 0)) == tg_id
            match_nick = acc is not None and item.get("account_nickname") == acc.get("nickname")
            if match_tg or match_nick:
                result.append({
                    "id": item.get("id"),
                    "position": pos,
                    "label": get_position_label(pos, item.get("org")),
                    "status": item.get("status", "pending"),
                    "date": item.get("date", ""),
                    "text": item.get("text", ""),
                })
    result.sort(key=lambda x: x.get("date", ""), reverse=True)
    return web.json_response({"ok": True, "items": result})


async def api_apply(request: web.Request):
    acc, tg_id = get_logged_in_account(request)
    init_data = request.headers.get("X-Telegram-Init-Data", "")
    tg_user = validate_init_data(init_data)

    if not acc and not (tg_user and tg_user.get("id")):
        return web.json_response(
            {"ok": False, "error": "Войдите или зарегистрируйтесь в аккаунте."},
            status=401,
        )

    user_id = int(tg_user["id"]) if tg_user and tg_user.get("id") else int(acc.get("tg_id") or 0)
    username = tg_user.get("username") if tg_user else None
    full_name = acc["nickname"] if acc else (
        ((tg_user.get("first_name") or "") + (" " + tg_user["last_name"] if tg_user.get("last_name") else "")).strip() or "Без имени"
    )

    if user_id and is_banned(user_id):
        return web.json_response({"ok": False, "error": "Вы заблокированы в боте."}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Неверный запрос"}, status=400)

    position = body.get("position")
    org = body.get("org")
    app_text = (body.get("text") or "").strip()

    if position not in ("admin", "media", "leader", "helper", "complaint") or not app_text:
        return web.json_response({"ok": False, "error": "Некорректные данные"}, status=400)
    if position == "leader" and not org:
        return web.json_response({"ok": False, "error": "Не выбрана организация"}, status=400)

    settings = get_settings()
    if position == "admin" and not settings.get("admin"):
        return web.json_response({"ok": False, "error": "Заявки на Администратора закрыты"})
    if position == "helper" and not settings.get("helper"):
        return web.json_response({"ok": False, "error": "Заявки на Игрового помощника закрыты"})
    if position == "media" and not settings.get("media"):
        return web.json_response({"ok": False, "error": "Заявки на Медиа-админа закрыты"})
    if position == "leader":
        if not settings.get("leader", {}).get(org):
            return web.json_response({"ok": False, "error": f"Заявки на {org} закрыты"})

    cd_id = user_id or hash(acc["nickname"])
    can_apply, remaining_sec = check_cooldown(cd_id, position, org)
    if not can_apply:
        hours = remaining_sec // 3600
        minutes = (remaining_sec % 3600) // 60
        time_str = f"{hours} ч. {minutes} мин." if hours else f"{minutes} мин."
        return web.json_response({"ok": False, "error": f"Повторная подача через {time_str}"})

    if user_id:
        add_user(user_id, username, full_name)

    apps = get_applications()
    app_id = f"{user_id or 'acc'}_{int(datetime.now().timestamp())}"
    application = {
        "id": app_id,
        "user_id": user_id,
        "account_nickname": acc["nickname"] if acc else None,
        "username": username,
        "full_name": full_name,
        "text": app_text,
        "date": datetime.now().isoformat(),
        "status": "pending",
        "org": org,
        "source": "miniapp",
    }
    if position not in apps:
        apps[position] = []
    apps[position].append(application)
    save_applications(apps)
    set_cooldown(cd_id, position, org)

    pos_name = get_position_label(position, org)
    username_str = f"@{username}" if username else (acc["nickname"] if acc else "нет юзера")
    header = "⚠️ Новая жалоба на администрацию" if position == "complaint" else f"📩 Новая заявка на {pos_name}"
    notify = (
        f"<b>{header}</b> <i>(Mini App)</i>\n\n"
        f"<b>От:</b> {full_name} ({username_str})\n"
        f"<b>ID:</b> <code>{user_id or '—'}</code>\n\n"
        f"<b>Текст:</b>\n"
        f"<b>{app_text}</b>"
    )
    try:
        await bot.send_message(
            ADMIN_ID,
            notify,
            reply_markup=get_app_action_keyboard(app_id, position, user_id or None, username, org),
        )
    except Exception as e:
        logger.error(f"Notify admin from miniapp failed: {e}")

    if user_id:
        try:
            msg_user = (
                "<b>✅ Ваша жалоба отправлена на рассмотрение руководству сервера!</b>"
                if position == "complaint"
                else SUCCESS_TEXT
            )
            await bot.send_message(user_id, msg_user)
        except Exception:
            pass

    return web.json_response({"ok": True})


async def index_handler(request: web.Request):
    index = STATIC_DIR / "index.html"
    if not index.exists():
        root_index = Path(__file__).parent / "index.html"
        if root_index.exists():
            return web.FileResponse(root_index)
        return web.Response(text="Mini App not found", status=404)
    return web.FileResponse(index)


def create_web_app() -> web.Application:
    app = web.Application()
    app.router.add_get("/", index_handler)
    app.router.add_get("/miniapp", index_handler)
    app.router.add_get("/miniapp/", index_handler)
    app.router.add_get("/api/status", api_status)
    app.router.add_get("/api/my_apps", api_my_apps)
    app.router.add_post("/api/apply", api_apply)
    app.router.add_get("/api/auth/me", api_auth_me)
    app.router.add_post("/api/auth/register", api_auth_register)
    app.router.add_post("/api/auth/login", api_auth_login)
    app.router.add_post("/api/auth/logout", api_auth_logout)
    if STATIC_DIR.exists():
        app.router.add_static("/static/", path=STATIC_DIR, name="static")
    return app


async def main():
    logger.info("Бот Sakura Mobile запускается...")
    await bot.set_my_commands([
        BotCommand(command="start", description="Главное меню / Начать"),
        BotCommand(command="panel", description="Панель управления (только админ)"),
        BotCommand(command="cancel", description="Отменить текущее действие"),
    ])
    await update_bot_profile()

    webapp_url = WEBAPP_URL
    if not webapp_url:
        host = (
            os.getenv("DOMAIN")
            or os.getenv("BOTHHOST_DOMAIN")
            or os.getenv("WEB_HOST")
            or ""
        ).strip()
        if host:
            if not host.startswith("http"):
                host = "https://" + host
            webapp_url = host.rstrip("/")

    if webapp_url:
        menu_url = webapp_url if webapp_url.endswith("/") else webapp_url + "/"
        try:
            await bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(
                    text="Sakura App",
                    web_app=WebAppInfo(url=menu_url),
                )
            )
            logger.info(f"Mini App menu button set: {menu_url}")
        except Exception as e:
            logger.error(f"Не удалось установить кнопку Mini App: {e}")
    else:
        logger.warning("DOMAIN/WEBAPP_URL не задан — кнопка Mini App не установлена.")

    web_app = create_web_app()
    runner = web.AppRunner(web_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", WEB_PORT)
    await site.start()
    logger.info(f"Mini App web server on port {WEB_PORT}")

    try:
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
