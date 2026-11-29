import os
import logging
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
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID")  # ID чата/группы, куда будут приходить заявки

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN не найден! Добавь его в переменные окружения или .env")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
storage = MemoryStorage()
dp = Dispatcher(storage=storage)


# ==================== СОСТОЯНИЯ ====================
class ApplicationForm(StatesGroup):
    waiting_for_admin_application = State()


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


ADMIN_INFO_TEXT = """<b>В данном разделе вы можете подать заявку на пост Администратора проекта Sakura Mobile.</b>

<b>Всего 3 этапа отбора:</b>
1. Ваше заявление
2. Прохождение обзвона
3. Согласование вашей кандидатуры с руководством проекта

<b>Критерии для подачи заявления:</b>
1. Возраст 14+ лет (есть исключения)
2. Адекватность и грамотность
3. Знания правил сервера и администрации
4. Ориентирование по местности / GPS
5. Наличие 3+ уровня в игре
6. Возможность отыгрывать игровую норму в день
7. В соц. сетях вы не должны быть подписаны на паблики/беседы/группы, которые наносят репутационный вред проекту или занимаются продажей/покупкой игровой валюты/ценностей

<b>ВОЗМОЖНЫЕ ПРИЧИНЫ ОТКАЗА:</b>
• Возрастная категория составляет ниже условия
• Низкий игровой уровень
• Заявление составлено не по форме бланка
• Копирование информации с других заявлений
• Многократное нарушение в процессе игры / недоверие проверяющего / девиантное поведение
• Блокировки чата по серьёзным причинам (оскорбление администрации, упоминание родных и тому подобное)
• Низкий уровень познаний в игровом моде, системах, событиях, правилах
• Активные серьёзные наказания на аккаунте (баны/варны)
• В соц. сетях подписаны на паблики/беседы/группы, которые наносят репутационный вред проекту или занимаются продажей/покупкой игровой валюты/ценностей
• Ваш профиль должен быть открыт

<b>Что нужно выучить для успешного прохождения обзвона на пост Администратора:</b>
1. Раздел со всеми правилами проекта
2. GPS-навигация
3. Команды сервера
4. Правила и обязанности администрации проекта

<b>Sakura Mobile</b>"""


FORM_TEMPLATE = """<b>Заполните заявление и отправьте его сюда в чат:</b>

1. Ваш игровой никнейм:
2. Игровой уровень:
3. Ваш возраст:
4. Ваш часовой пояс:
5. Ознакомлены ли вы со всеми правилами проекта Sakura Mobile?:

<i>Просто скопируйте шаблон, заполните и отправьте одним сообщением.</i>"""


# ==================== ХЕНДЛЕРЫ ====================
@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    full_name = message.from_user.full_name or message.from_user.username or "Игрок"
    await message.answer(
        get_start_text(full_name),
        reply_markup=get_main_keyboard()
    )


@dp.callback_query(F.data == "back_to_main")
async def back_to_main(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    full_name = callback.from_user.full_name or callback.from_user.username or "Игрок"
    await callback.message.edit_text(
        get_start_text(full_name),
        reply_markup=get_main_keyboard()
    )
    await callback.answer()


@dp.callback_query(F.data == "apply_admin")
async def apply_admin(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        ADMIN_INFO_TEXT,
        reply_markup=get_continue_keyboard()
    )
    await callback.answer()


@dp.callback_query(F.data == "continue_admin")
async def continue_admin(callback: CallbackQuery, state: FSMContext):
    await state.set_state(ApplicationForm.waiting_for_admin_application)
    await callback.message.edit_text(FORM_TEMPLATE)
    await callback.answer()


@dp.callback_query(F.data == "apply_leader")
async def apply_leader(callback: CallbackQuery):
    await callback.answer("Раздел «Лидер» пока в разработке. Скоро будет доступен!", show_alert=True)


@dp.callback_query(F.data == "apply_media")
async def apply_media(callback: CallbackQuery):
    await callback.answer("Раздел «Медиа-админ» пока в разработке. Скоро будет доступен!", show_alert=True)


@dp.message(ApplicationForm.waiting_for_admin_application)
async def process_admin_application(message: Message, state: FSMContext):
    if not message.text:
        await message.answer("Пожалуйста, отправьте текстовое заявление.")
        return

    user = message.from_user
    application_text = message.text

    # Подтверждение пользователю
    await message.answer(
        "<b>✅ Заявление успешно отправлено!</b>\n\n"
        "Ожидайте ответа от администрации проекта.\n"
        "Обычно рассмотрение занимает некоторое время."
    )

    # Пересылка админам
    admin_text = (
        f"<b>📩 Новая заявка на Администратора</b>\n\n"
        f"<b>От:</b> {user.full_name} (@{user.username or 'нет'})\n"
        f"<b>ID:</b> <code>{user.id}</code>\n\n"
        f"<b>Заявление:</b>\n{application_text}"
    )

    if ADMIN_CHAT_ID:
        try:
            await bot.send_message(chat_id=ADMIN_CHAT_ID, text=admin_text)
        except Exception as e:
            logger.error(f"Не удалось отправить заявку админам: {e}")
            # На всякий случай отправим себе в личку, если админ-чат не настроен
            await message.answer("⚠️ Заявка принята, но возникла ошибка при пересылке администрации. Сообщите об этом вручную.")
    else:
        logger.warning("ADMIN_CHAT_ID не указан — заявка никуда не отправлена")

    await state.clear()


@dp.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Действие отменено. Нажми /start чтобы начать заново.")


# ==================== ЗАПУСК ====================
async def main():
    logger.info("Бот Sakura Mobile запускается...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
