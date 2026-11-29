import os
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
# Жёстко прописанный админ
ADMIN_ID = 8307576276

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не найден! Добавь его в переменные окружения или .env")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
storage = MemoryStorage()
dp = Dispatcher(storage=storage)

# ==================== ХРАНИЛИЩЕ (JSON) ====================
DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)

APPLICATIONS_FILE = DATA_DIR / "applications.json"
USERS_FILE = DATA_DIR / "users.json"
SETTINGS_FILE = DATA_DIR / "settings.json"
BANS_FILE = DATA_DIR / "bans.json"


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


def get_applications():
    return load_json(APPLICATIONS_FILE, {"leader": [], "admin": [], "media": []})


def save_applications(data):
    save_json(APPLICATIONS_FILE, data)


def get_users():
    return load_json(USERS_FILE, [])


def save_users(data):
    save_json(USERS_FILE, data)


def get_settings():
    return load_json(SETTINGS_FILE, {
        "admin_open": True,
        "leader_open": False,
        "media_open": False
    })


def save_settings(data):
    save_json(SETTINGS_FILE, data)


def get_bans():
    return load_json(BANS_FILE, {})


def save_bans(data):
    save_json(BANS_FILE, data)


def is_banned(user_id: int) -> bool:
    bans = get_bans()
    ban = bans.get(str(user_id))
    if not ban:
        return False
    if ban.get("until") is None:  # перманент
        return True
    until = datetime.fromisoformat(ban["until"])
    if datetime.now() > until:
        # бан истёк
        del bans[str(user_id)]
        save_bans(bans)
        return False
    return True


def add_user(user_id: int, username: str | None, full_name: str):
    users = get_users()
    for u in users:
        if u["id"] == user_id:
            u["username"] = username
            u["full_name"] = full_name
            save_users(users)
            return
    users.append({
        "id": user_id,
        "username": username,
        "full_name": full_name,
        "joined": datetime.now().isoformat()
    })
    save_users(users)


# ==================== СОСТОЯНИЯ ====================
class ApplicationForm(StatesGroup):
    waiting_for_admin_application = State()


class AdminStates(StatesGroup):
    waiting_ban_username = State()
    waiting_ban_days = State()
    waiting_unban_username = State()
    waiting_broadcast = State()


# ==================== КЛАВИАТУРЫ ====================
def get_main_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👑 Лидер", callback_data="apply_leader")],
        [InlineKeyboardButton(text="🛡 Администратор", callback_data="apply_admin")],
        [InlineKeyboardButton(text="📸 Медиа-админ", callback_data="apply_media")],
    ])


def get_continue_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➡️ Продолжить", callback_data="continue_admin")],
        [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")],
    ])


def get_form_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_admin_info")],
    ])


def get_admin_panel_keyboard() -> InlineKeyboardMarkup:
    settings = get_settings()
    admin_status = "✅ Открыт" if settings.get("admin_open") else "❌ Закрыт"
    leader_status = "✅ Открыт" if settings.get("leader_open") else "❌ Закрыт"
    media_status = "✅ Открыт" if settings.get("media_open") else "❌ Закрыт"

    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📋 Заявки на Лидера", callback_data="view_apps_leader")],
        [InlineKeyboardButton(text="📋 Заявки на Администратора", callback_data="view_apps_admin")],
        [InlineKeyboardButton(text="📋 Заявки на Медиа-админа", callback_data="view_apps_media")],
        [InlineKeyboardButton(text="─────────────────", callback_data="ignore")],
        [InlineKeyboardButton(text=f"Админка: {admin_status}", callback_data="toggle_admin")],
        [InlineKeyboardButton(text=f"Лидер: {leader_status}", callback_data="toggle_leader")],
        [InlineKeyboardButton(text=f"Медиа: {media_status}", callback_data="toggle_media")],
        [InlineKeyboardButton(text="─────────────────", callback_data="ignore")],
        [InlineKeyboardButton(text="🚫 Забанить пользователя", callback_data="ban_user")],
        [InlineKeyboardButton(text="✅ Разбанить пользователя", callback_data="unban_user")],
        [InlineKeyboardButton(text="📢 Рассылка всем", callback_data="broadcast")],
        [InlineKeyboardButton(text="◀️ Закрыть панель", callback_data="close_panel")],
    ])


def get_app_action_keyboard(app_id: str, position: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Одобрить", callback_data=f"approve:{position}:{app_id}"),
            InlineKeyboardButton(text="❌ Отказать", callback_data=f"reject:{position}:{app_id}"),
        ]
    ])


# ==================== ТЕКСТЫ ====================
def get_start_text(full_name: str) -> str:
    return (
        f"<b>Привет, {full_name}!</b>\n\n"
        f"<b>Рады видеть тебя на проекте Sakura Mobile.</b>\n\n"
        f"Здесь ты можешь подать заявление на посты:\n"
        f"• <b>Лидера</b>\n"
        f"• <b>Администратора</b>\n"
        f"• <b>Медиа-админа</b>\n\n"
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
    "<blockquote><b>ВОЗМОЖНЫЕ ПРИЧИНЫ ОТКАЗА:\n"
    "• Возрастная категория составляет ниже условия\n"
    "• Низкий игровой уровень\n"
    "• Заявление составлено не по форме бланка\n"
    "• Копирование информации с других заявлений\n"
    "• Многократное нарушение в процессе игры / недоверие проверяющего / девиантное поведение\n"
    "• Блокировки чата по серьёзным причинам (оскорбление администрации, упоминание родных и тому подобное)\n"
    "• Низкий уровень познаний в игровом моде, системах, событиях, правилах\n"
    "• Активные серьёзные наказания на аккаунте (баны/варны)\n"
    "• В соц. сетях подписаны на паблики/беседы/группы, которые наносят репутационный вред проекту или занимаются продажей/покупкой игровой валюты/ценностей\n"
    "• Ваш профиль должен быть открыт</b></blockquote>\n\n"
    "<blockquote><b>Что нужно выучить для успешного прохождения обзвона на пост Администратора:\n"
    "1. Раздел со всеми правилами проекта\n"
    "2. GPS-навигация\n"
    "3. Команды сервера\n"
    "4. Правила и обязанности администрации проекта</b></blockquote>\n\n"
    "<b>Sakura Mobile</b>"
)


FORM_TEMPLATE = (
    "<b>Заполните заявление и отправьте его сюда в чат:</b>\n\n"
    "<b>1. Ваш игровой никнейм:</b>\n"
    "<b>2. Игровой уровень:</b>\n"
    "<b>3. Ваш возраст:</b>\n"
    "<b>4. Ваш часовой пояс:</b>\n"
    "<b>5. Ознакомлены ли вы с правилами проекта?:</b>\n"
    "<b>6. Ознакомлены ли вы с правилами Администрации?:</b>\n"
    "<b>7. Готовы ли выполнять суточную норму администрации?:</b>\n\n"
    "<b>Просто скопируйте шаблон, заполните и отправьте одним сообщением.</b>"
)


SUCCESS_TEXT = (
    "<b>✅ Заявление успешно отправлено!</b>\n\n"
    "<b>Ожидайте ответа от старшей администрации проекта.</b>\n"
    "<b>Обычно рассмотрение занимает некоторое время.</b>\n"
    "<b>В случае успешного прохождения отбора вы будете приглашены в группу для дальнейшего прохождения обзвона.</b>\n"
    "<b>Администрация сообщит вам, прошли вы отбор или нет, в личные сообщения бота либо же вам напишут в личку!</b>"
)


CLOSED_TEXT = (
    "<b>К сожалению, на данный пост заявки на данный момент закрыты.</b>\n"
    "<b>Мы сообщим при открытии набора.</b>"
)


# ==================== ХЕНДЛЕРЫ ====================
@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    user = message.from_user

    if is_banned(user.id):
        await message.answer("<b>Вы заблокированы в этом боте.</b>")
        return

    add_user(user.id, user.username, user.full_name or "Без имени")

    full_name = user.full_name or user.username or "Игрок"
    text = get_start_text(full_name)

    # Кнопка панели только для админа
    kb = get_main_keyboard()
    if user.id == ADMIN_ID:
        kb.inline_keyboard.append([InlineKeyboardButton(text="⚙️ Панель управления", callback_data="admin_panel")])

    await message.answer(text, reply_markup=kb)


@dp.callback_query(F.data == "back_to_main")
async def back_to_main(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = callback.from_user
    full_name = user.full_name or user.username or "Игрок"
    kb = get_main_keyboard()
    if user.id == ADMIN_ID:
        kb.inline_keyboard.append([InlineKeyboardButton(text="⚙️ Панель управления", callback_data="admin_panel")])
    await callback.message.edit_text(get_start_text(full_name), reply_markup=kb)
    await callback.answer()


@dp.callback_query(F.data == "apply_admin")
async def apply_admin(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    settings = get_settings()
    if not settings.get("admin_open", True):
        await callback.message.edit_text(CLOSED_TEXT, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
        ]))
        await callback.answer()
        return

    await callback.message.edit_text(ADMIN_INFO_TEXT, reply_markup=get_continue_keyboard())
    await callback.answer()


@dp.callback_query(F.data == "continue_admin")
async def continue_admin(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ApplicationForm.waiting_for_admin_application)
    await callback.message.edit_text(FORM_TEMPLATE, reply_markup=get_form_keyboard())
    await callback.answer()


@dp.callback_query(F.data == "back_to_admin_info")
async def back_to_admin_info(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(ADMIN_INFO_TEXT, reply_markup=get_continue_keyboard())
    await callback.answer()


@dp.callback_query(F.data == "apply_leader")
async def apply_leader(callback: CallbackQuery):
    settings = get_settings()
    if not settings.get("leader_open", False):
        await callback.message.edit_text(CLOSED_TEXT, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
        ]))
    else:
        await callback.answer("Раздел «Лидер» пока в разработке.", show_alert=True)
    await callback.answer()


@dp.callback_query(F.data == "apply_media")
async def apply_media(callback: CallbackQuery):
    settings = get_settings()
    if not settings.get("media_open", False):
        await callback.message.edit_text(CLOSED_TEXT, reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_main")]
        ]))
    else:
        await callback.answer("Раздел «Медиа-админ» пока в разработке.", show_alert=True)
    await callback.answer()


@dp.message(ApplicationForm.waiting_for_admin_application)
async def process_admin_application(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("<b>Пожалуйста, отправьте текстовое заявление.</b>")
        return

    user = message.from_user
    if is_banned(user.id):
        await message.answer("<b>Вы заблокированы в этом боте.</b>")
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
        "status": "pending"
    }
    apps["admin"].append(application)
    save_applications(apps)

    await message.answer(SUCCESS_TEXT)
    await state.clear()

    # Уведомление админу
    try:
        username_str = f"@{user.username}" if user.username else "нет юзера"
        notify = (
            f"<b>📩 Новая заявка на Администратора</b>\n\n"
            f"<b>От:</b> {user.full_name} ({username_str})\n"
            f"<b>ID:</b> <code>{user.id}</code>\n\n"
            f"<b>Заявление:</b>\n{message.text}"
        )
        await bot.send_message(ADMIN_ID, notify, reply_markup=get_app_action_keyboard(app_id, "admin"))
    except Exception as e:
        logger.error(f"Не удалось уведомить админа: {e}")


@dp.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("<b>Действие отменено. Нажми /start чтобы начать заново.</b>")


# ==================== АДМИН-ПАНЕЛЬ ====================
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
    kb = get_main_keyboard()
    if user.id == ADMIN_ID:
        kb.inline_keyboard.append([InlineKeyboardButton(text="⚙️ Панель управления", callback_data="admin_panel")])
    await callback.message.edit_text(get_start_text(full_name), reply_markup=kb)
    await callback.answer()


@dp.callback_query(F.data == "ignore")
async def ignore_callback(callback: CallbackQuery):
    await callback.answer()


# --- Просмотр заявок ---
@dp.callback_query(F.data.startswith("view_apps_"))
async def view_applications(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return

    position = callback.data.replace("view_apps_", "")  # leader / admin / media
    apps = get_applications()
    position_apps = [a for a in apps.get(position, []) if a.get("status") == "pending"]

    if not position_apps:
        await callback.answer("Нет активных заявок.", show_alert=True)
        return

    pos_names = {"leader": "Лидера", "admin": "Администратора", "media": "Медиа-админа"}
    await callback.message.answer(f"<b>📋 Заявки на {pos_names.get(position, position)} ({len(position_apps)} шт.):</b>")

    for app in position_apps:
        username_str = f"@{app['username']}" if app.get("username") else "нет юзера"
        text = (
            f"<b>Заявка ID:</b> <code>{app['id']}</code>\n"
            f"<b>От:</b> {app.get('full_name', '—')} ({username_str})\n"
            f"<b>User ID:</b> <code>{app['user_id']}</code>\n"
            f"<b>Дата:</b> {app.get('date', '—')[:19].replace('T', ' ')}\n\n"
            f"<b>Текст заявления:</b>\n{app['text']}"
        )
        await callback.message.answer(text, reply_markup=get_app_action_keyboard(app["id"], position))

    await callback.answer()


# --- Одобрить / Отказать ---
@dp.callback_query(F.data.startswith("approve:") | F.data.startswith("reject:"))
async def process_decision(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return

    parts = callback.data.split(":")
    action = parts[0]  # approve / reject
    position = parts[1]
    app_id = parts[2]

    apps = get_applications()
    position_apps = apps.get(position, [])
    app = next((a for a in position_apps if a["id"] == app_id), None)

    if not app:
        await callback.answer("Заявка не найдена или уже обработана.", show_alert=True)
        return

    if app.get("status") != "pending":
        await callback.answer("Заявка уже обработана.", show_alert=True)
        return

    pos_names = {
        "leader": "Лидера",
        "admin": "Администратора",
        "media": "Медиа-админа"
    }
    pos_name = pos_names.get(position, position)

    if action == "approve":
        app["status"] = "approved"
        user_text = (
            f"<b>Привет!</b>\n\n"
            f"<b>Ты прошёл отбор на пост {pos_name}.</b>\n"
            f"<b>Вступай в группу для дальнейшего прохождения обзвона — пока нет.</b>"
        )
        admin_note = f"✅ Заявка {app_id} <b>одобрена</b>."
    else:
        app["status"] = "rejected"
        user_text = (
            f"<b>Привет!</b>\n\n"
            f"<b>Твоя заявка не соответствует критериям.</b>\n"
            f"<b>Отказано. Попробуй в следующий раз подать новую заявку.</b>"
        )
        admin_note = f"❌ Заявка {app_id} <b>отклонена</b>."

    save_applications(apps)

    # Сообщение пользователю
    try:
        await bot.send_message(app["user_id"], user_text)
    except Exception as e:
        logger.error(f"Не удалось отправить сообщение пользователю {app['user_id']}: {e}")
        admin_note += "\n⚠️ Не удалось отправить сообщение пользователю (возможно, заблокировал бота)."

    await callback.message.edit_text(callback.message.text + f"\n\n{admin_note}")
    await callback.answer("Готово!")


# --- Открыть / Закрыть набор ---
@dp.callback_query(F.data.in_({"toggle_admin", "toggle_leader", "toggle_media"}))
async def toggle_position(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return

    settings = get_settings()
    key_map = {
        "toggle_admin": "admin_open",
        "toggle_leader": "leader_open",
        "toggle_media": "media_open"
    }
    key = key_map[callback.data]
    settings[key] = not settings.get(key, False)
    save_settings(settings)

    status = "открыт" if settings[key] else "закрыт"
    await callback.answer(f"Набор теперь {status}", show_alert=True)
    await callback.message.edit_reply_markup(reply_markup=get_admin_panel_keyboard())


# --- Бан ---
@dp.callback_query(F.data == "ban_user")
async def ban_user_start(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_ban_username)
    await callback.message.answer(
        "<b>🚫 Бан пользователя</b>\n\n"
        "Отправь <b>юзернейм</b> (без @) или <b>ID</b> пользователя, которого нужно забанить.\n"
        "Или /cancel для отмены."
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
        f"<b>Цель:</b> {text}\n\n"
        "Отправь количество <b>дней</b> бана (число).\n"
        "Или напиши <b>0</b> / <b>перм</b> для перманентного бана.\n"
        "/cancel — отмена."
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
            await message.answer("<b>Некорректное число дней. Попробуй ещё раз или /cancel</b>")
            return

    # Ищем user_id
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
        await message.answer(
            f"<b>Пользователь «{target}» не найден в базе бота.</b>\n"
            "Он должен хотя бы раз написать /start.\n"
            "Можешь указать его числовой ID, если знаешь."
        )
        await state.clear()
        return

    bans = get_bans()
    bans[str(user_id)] = {
        "username": username,
        "until": until,
        "banned_by": message.from_user.id,
        "date": datetime.now().isoformat()
    }
    save_bans(bans)

    await message.answer(
        f"<b>✅ Пользователь забанен</b>\n"
        f"ID: <code>{user_id}</code>\n"
        f"Юзер: @{username or '—'}\n"
        f"Срок: {days_str}"
    )
    await state.clear()

    try:
        await bot.send_message(user_id, "<b>Вы были заблокированы в боте Sakura Mobile.</b>")
    except Exception:
        pass


# --- Разбан ---
@dp.callback_query(F.data == "unban_user")
async def unban_user_start(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_unban_username)
    await callback.message.answer(
        "<b>✅ Разбан пользователя</b>\n\n"
        "Отправь <b>юзернейм</b> (без @) или <b>ID</b> пользователя.\n"
        "/cancel — отмена."
    )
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
        # также ищем в банах
        if not user_id:
            for uid, info in bans.items():
                if info.get("username") and info["username"].lower() == target.lower():
                    user_id = uid
                    break

    if not user_id or user_id not in bans:
        await message.answer(f"<b>Пользователь «{target}» не найден в списке банов.</b>")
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


# --- Рассылка ---
@dp.callback_query(F.data == "broadcast")
async def broadcast_start(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    await state.set_state(AdminStates.waiting_broadcast)
    await callback.message.answer(
        "<b>📢 Рассылка</b>\n\n"
        "Отправь текст сообщения, которое получат все пользователи бота.\n"
        "Можно использовать HTML-разметку (<b>жирный</b> и т.д.).\n"
        "/cancel — отмена."
    )
    await callback.answer()


@dp.message(AdminStates.waiting_broadcast)
async def broadcast_send(message: Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return

    text = message.text
    users = get_users()
    success = 0
    fail = 0

    await message.answer(f"<b>Начинаю рассылку на {len(users)} пользователей...</b>")

    for u in users:
        try:
            await bot.send_message(u["id"], text)
            success += 1
        except Exception:
            fail += 1

    await message.answer(
        f"<b>✅ Рассылка завершена</b>\n"
        f"Успешно: {success}\n"
        f"Не доставлено: {fail}"
    )
    await state.clear()


# ==================== ЗАПУСК ====================
async def main():
    logger.info("Бот Sakura Mobile запускается...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
