import asyncio
import random
import logging
import os
import sys
import time
from pathlib import Path
from datetime import datetime
from telegram import (
    Update,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
    ConversationHandler
)
from config import BOT_TOKEN, ADMIN_CHAT_ID, SBP_PHONE, SBP_CARD_OWNER
from database import init_db, get_user, save_user, set_payment_pending, approve_user

# Этапы диалога
PHONE, VIEW_RESULTS, PAYMENT_SCREEN, WAITING_SCREENSHOT = range(4)

# Путь к PID файлу
PID_FILE = Path(__file__).parent / "bot.pid"

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ------------------------------------------------------
# 🔄 Анимация мини-спиннера
# ------------------------------------------------------
async def animate_spinner(bot, chat_id, message_id, text="Загрузка"):
    frames = ["⠋","⠙","⠹","⠸","⠼","⠴","⠦","⠧","⠇","⠏"]
    for i in range(15):
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=f"{text} {frames[i % len(frames)]}"
        )
        await asyncio.sleep(0.1)

# ------------------------------------------------------
# 🔄 Мини ProgressBar (▰▰▱▱ 50%)
# ------------------------------------------------------
async def animate_progress(bot, chat_id, message_id):
    total = 10
    for i in range(total + 1):
        bar = "▰" * i + "▱" * (total - i)
        pct = int(i / total * 100)
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=f"📊 Прогресс анализа:\n[{bar}] {pct}%"
        )
        await asyncio.sleep(0.25)

# ------------------------------------------------------
# ⏱ Таймер проверки (обновление текста каждую секунду)
# ------------------------------------------------------
async def check_timer(bot, chat_id, message_id, seconds=5):
    for sec in range(seconds, 0, -1):
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=f"⏳ Проверка... {sec} сек."
        )
        await asyncio.sleep(1)
    await bot.edit_message_text(
        chat_id=chat_id,
        message_id=message_id,
        text="✅ Проверка завершена!"
    )

# ------------------------------------------------------
# 🚀 START — начало диалога
# ------------------------------------------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return PHONE

    user_id = update.effective_user.id
    username = update.effective_user.username or "неизвестен"

    # Очищаем прошлые данные
    if context.user_data:
        context.user_data.clear()

    # Отправка админу уведомления
    try:
        first_name = update.effective_user.first_name or "неизвестно"
        last_name = update.effective_user.last_name or ""
        full_name = f"{first_name} {last_name}".strip()
        
        admin_notification = (
            f"🔔 *Новый пользователь запустил бота*\n\n"
            f"👤 Имя: {full_name}\n"
            f"📱 Username: @{username}\n"
            f"🆔 ID: `{user_id}`\n"
            f"⏰ Время: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        )
        
        await context.bot.send_message(
            chat_id=ADMIN_CHAT_ID,
            text=admin_notification,
            parse_mode="Markdown"
        )
    except Exception as e:
        logger.error(f"Ошибка при отправке уведомления администратору: {e}")

    welcome = (
        "👋 *Привет!*\n\n"
        "Я покажу, как тебя записали в контактах других людей.\n\n"
        "📱 *Отправь номер телефона:*\n"
        "• +79991234567\n"
        "• 89991234567"
    )

    await update.message.reply_text(welcome, parse_mode="Markdown")
    return PHONE


# ------------------------------------------------------
# 📱 ПОЛУЧЕНИЕ НОМЕРА + КРАСИВЫЙ ПРОГРЕСС
# ------------------------------------------------------
async def receive_phone(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return PHONE

    phone = update.message.text.strip()
    normalized = None

    # Валидация телефона
    if phone.startswith("+7") and len(phone) == 12 and phone[1:].isdigit():
        normalized = phone
    elif phone.startswith("8") and len(phone) == 11 and phone.isdigit():
        normalized = "+7" + phone[1:]
    else:
        await update.message.reply_text(
            "❌ *Неверный формат*\n"
            "Отправь номер в виде:\n"
            "• +79991234567\n"
            "• 89991234567",
            parse_mode="Markdown"
        )
        return PHONE

    if context.user_data is None:
        return PHONE
    
    context.user_data["phone_number"] = normalized

    # Создаём сообщение для анимации
    msg = await update.message.reply_text("🔍 Запускаю поиск...")

    # Шаги
    search_steps = [
        "🔌 Подключение к базе...",
        "📡 Запрос данных...",
        "🔍 Поиск записей...",
        "📊 Анализ информации..."
    ]

    # Обновляем сообщение по шагам
    for step in search_steps:
        await msg.edit_text(step)
        await asyncio.sleep(1.0)

    # Анимация спиннера
    await animate_spinner(
        bot=context.bot,
        chat_id=msg.chat_id,
        message_id=msg.message_id,
        text="Обработка"
    )

    # ProgressBar
    await animate_progress(
        bot=context.bot,
        chat_id=msg.chat_id,
        message_id=msg.message_id
    )

    # Генерация найденных записей
    found = random.randint(30, 60)

    # Финальный текст
    await msg.edit_text(
        f"✅ *Поиск завершён!*\n\n"
        f"📞 Номер: *{normalized}*\n"
        f"📊 Найдено: *{found} записей*\n\n"
        f"Хочешь посмотреть, как тебя записали?",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("👀 Посмотреть записи", callback_data="view_records")]
        ])
    )

    return VIEW_RESULTS


# ------------------------------------------------------
# 👀 ПРОСМОТР ЗАПИСЕЙ
# ------------------------------------------------------
async def view_records(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query:
        return VIEW_RESULTS
    
    await query.answer()
    
    if context.user_data is None:
        await query.edit_message_text("❌ Ошибка: данные не найдены")
        return ConversationHandler.END
    
    phone = context.user_data.get("phone_number")
    if not phone:
        await query.edit_message_text("❌ Ошибка: номер телефона не найден")
        return ConversationHandler.END
    
    explanation = (
        "💡 *Важная информация*\n\n"
        "Наш сервис требует хранение данных в датацентрах, которые не являются бесплатными. "
        "Мы не занимаемся рекламой товаров и услуг.\n\n"
        "Для доступа к записям о тебе необходимо выбрать тариф:"
    )
    
    await query.edit_message_text(
        explanation,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("💳 Выбрать тариф", callback_data="choose_plan")],
        ])
    )
    
    return PAYMENT_SCREEN


# ------------------------------------------------------
# 💳 ВЫБОР ТАРИФА
# ------------------------------------------------------
async def choose_plan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query:
        return PAYMENT_SCREEN
    
    await query.answer()
    
    await query.edit_message_text(
        "💳 *Выбор тарифа*\n\n"
        "Доступные тарифы:\n"
        "• Одноразовый просмотр — 100₽\n"
        "• 2 дня — 199₽\n"
        "• 7 дней — 399₽\n\n"
        "Выберите тариф:",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("💵 Выбрать 100₽", callback_data="plan_100")],
            [InlineKeyboardButton("💵 Выбрать 199₽", callback_data="plan_199")],
            [InlineKeyboardButton("💵 Выбрать 399₽", callback_data="plan_399")],
            [InlineKeyboardButton("↩️ Назад", callback_data="view_records")],
        ])
    )
    return PAYMENT_SCREEN


# ------------------------------------------------------
# 💰 ОБРАБОТКА ВЫБОРА ТАРИФА И ФОРМИРОВАНИЕ ОПЛАТЫ
# ------------------------------------------------------
async def process_plan_selection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query:
        return PAYMENT_SCREEN
    
    await query.answer()
    
    if context.user_data is None:
        await query.edit_message_text("❌ Ошибка: данные не найдены")
        return ConversationHandler.END
    
    # Определяем выбранный тариф
    plan_data = query.data
    if plan_data == "plan_100":
        amount = 100
        plan_type = "single"
        plan_name = "Одноразовый просмотр"
    elif plan_data == "plan_199":
        amount = 199
        plan_type = "2d"
        plan_name = "2 дня"
    elif plan_data == "plan_399":
        amount = 399
        plan_type = "7d"
        plan_name = "7 дней"
    else:
        await query.edit_message_text("❌ Ошибка: неверный тариф")
        return PAYMENT_SCREEN
    
    # Сохраняем выбранный тариф
    context.user_data["selected_plan"] = plan_type
    context.user_data["plan_amount"] = amount
    context.user_data["plan_name"] = plan_name
    
    # Генерируем уникальный номер к оплате (можно использовать timestamp + случайное число)
    payment_id = f"{int(time.time())}{random.randint(1000, 9999)}"
    context.user_data["payment_id"] = payment_id
    
    # Сохраняем в БД статус ожидания оплаты
    if not update.effective_user:
        await query.edit_message_text("❌ Ошибка: пользователь не найден")
        return ConversationHandler.END
    
    user_id = update.effective_user.id
    phone = context.user_data.get("phone_number")
    set_payment_pending(user_id, phone)
    
    # Формируем сообщение с реквизитами для оплаты
    payment_message = (
        f"💳 *Оплата тарифа: {plan_name}*\n\n"
        f"💰 Сумма: *{amount}₽*\n\n"
        f"📱 *Реквизиты для оплаты по СБП:*\n"
        f"Номер телефона: `{SBP_PHONE}`\n"
        f"Получатель: {SBP_CARD_OWNER}\n\n"
        f"🔢 *Номер к оплате:* `{payment_id}`\n\n"
        f"После оплаты отправьте скриншот подтверждения оплаты."
    )
    
    await query.edit_message_text(
        payment_message,
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("↩️ Назад к тарифам", callback_data="choose_plan")],
        ])
    )
    
    return WAITING_SCREENSHOT


# ------------------------------------------------------
# 📸 ОБРАБОТКА СКРИНШОТА ОПЛАТЫ
# ------------------------------------------------------
async def receive_payment_screenshot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return WAITING_SCREENSHOT
    
    # Проверяем, что это фото или документ
    photo = update.message.photo
    document = update.message.document
    
    if not photo and not document:
        await update.message.reply_text(
            "❌ Пожалуйста, отправьте скриншот оплаты (фото или документ)"
        )
        return WAITING_SCREENSHOT
    
    if not update.effective_user:
        await update.message.reply_text("❌ Ошибка: пользователь не найден")
        return ConversationHandler.END
    
    user_id = update.effective_user.id
    username = update.effective_user.username or "неизвестен"
    
    if context.user_data is None:
        await update.message.reply_text("❌ Ошибка: данные не найдены")
        return ConversationHandler.END
    
    plan_name = context.user_data.get("plan_name", "неизвестный")
    amount = context.user_data.get("plan_amount", 0)
    payment_id = context.user_data.get("payment_id", "неизвестен")
    phone = context.user_data.get("phone_number", "неизвестен")
    
    # Отправляем скриншот админу для проверки
    try:
        admin_message = (
            f"📸 *Новый скриншот оплаты*\n\n"
            f"👤 Пользователь: @{username}\n"
            f"🆔 ID: {user_id}\n"
            f"📞 Телефон: {phone}\n"
            f"💳 Тариф: {plan_name}\n"
            f"💰 Сумма: {amount}₽\n"
            f"🔢 Номер к оплате: {payment_id}"
        )
        
        # Отправляем текст админу
        await context.bot.send_message(
            chat_id=ADMIN_CHAT_ID,
            text=admin_message,
            parse_mode="Markdown"
        )
        
        # Отправляем скриншот админу
        if photo:
            # Берем самое большое фото
            file_id = photo[-1].file_id
            await context.bot.send_photo(
                chat_id=ADMIN_CHAT_ID,
                photo=file_id,
                caption=f"Скриншот от @{username}"
            )
        elif document:
            file_id = document.file_id
            await context.bot.send_document(
                chat_id=ADMIN_CHAT_ID,
                document=file_id,
                caption=f"Скриншот от @{username}"
            )
    except Exception as e:
        logger.error(f"Ошибка при отправке скриншота админу: {e}")
    
    # Подтверждаем получение скриншота пользователю
    await update.message.reply_text(
        "✅ *Скриншот получен!*\n\n"
        "Ваш скриншот отправлен на проверку. "
        "После подтверждения оплаты вы получите доступ к записям.\n\n"
        "Обычно проверка занимает несколько минут.",
        parse_mode="Markdown"
    )
    
    return WAITING_SCREENSHOT


# ------------------------------------------------------
# ⚠️ ОБРАБОТЧИК ОШИБОК
# ------------------------------------------------------
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик ошибок"""
    error_str = str(context.error) if context.error else ""
    logger.error(f"Exception while handling an update: {context.error}", exc_info=context.error)
    
    # Обработка конфликта с другим экземпляром бота
    if isinstance(context.error, Exception) and ("Conflict" in error_str or "409" in error_str):
        logger.error("❌ КРИТИЧЕСКАЯ ОШИБКА: Другой экземпляр бота уже запущен!")
        logger.error("Остановите все другие экземпляры бота перед запуском нового.")
        logger.error("Используйте: pkill -f 'python.*bot.py'")
        # Удаляем PID файл при конфликте
        if PID_FILE.exists():
            try:
                PID_FILE.unlink()
            except:
                pass
        # Останавливаем приложение
        if context.application:
            await context.application.stop()
        sys.exit(1)
    
    # Для других ошибок можно отправить сообщение пользователю
    if isinstance(update, Update) and update.effective_chat:
        try:
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text="❌ Произошла ошибка. Попробуйте позже или используйте /start"
            )
        except:
            pass


# ------------------------------------------------------
# 🔒 ПРОВЕРКА НА СУЩЕСТВУЮЩИЙ ПРОЦЕСС
# ------------------------------------------------------
def check_existing_process() -> bool:
    """Проверяет, не запущен ли уже экземпляр бота"""
    if PID_FILE.exists():
        try:
            old_pid = int(PID_FILE.read_text().strip())
            # Проверяем, существует ли процесс с этим PID
            try:
                os.kill(old_pid, 0)  # Сигнал 0 не убивает процесс, только проверяет существование
                logger.warning(f"⚠️ Найден существующий процесс бота (PID: {old_pid})")
                logger.warning("Остановите его перед запуском нового экземпляра:")
                logger.warning(f"kill {old_pid}  или  pkill -f 'python.*bot.py'")
                return True
            except ProcessLookupError:
                # Процесс не существует, удаляем устаревший PID файл
                logger.info("Удаляю устаревший PID файл")
                PID_FILE.unlink()
        except (ValueError, OSError) as e:
            logger.warning(f"Ошибка при чтении PID файла: {e}")
            try:
                PID_FILE.unlink()
            except:
                pass
    return False


def create_pid_file() -> None:
    """Создает PID файл с текущим процессом"""
    try:
        PID_FILE.write_text(str(os.getpid()))
        logger.info(f"PID файл создан: {PID_FILE} (PID: {os.getpid()})")
    except Exception as e:
        logger.error(f"Не удалось создать PID файл: {e}")


def remove_pid_file() -> None:
    """Удаляет PID файл"""
    try:
        if PID_FILE.exists():
            PID_FILE.unlink()
            logger.info("PID файл удален")
    except Exception as e:
        logger.error(f"Не удалось удалить PID файл: {e}")


# ------------------------------------------------------
# 🚀 ГЛАВНАЯ ФУНКЦИЯ
# ------------------------------------------------------
def main():
    # Проверка на существующий процесс
    if check_existing_process():
        logger.error("❌ Бот уже запущен! Остановите существующий экземпляр перед запуском нового.")
        sys.exit(1)
    
    # Создаем PID файл
    create_pid_file()
    
    # Регистрируем обработчик для удаления PID файла при выходе
    import atexit
    atexit.register(remove_pid_file)
    
    # Инициализация БД
    init_db()
    
    # Создание приложения
    application = Application.builder().token(BOT_TOKEN).build()
    
    # ConversationHandler для основного диалога
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_phone)],
            VIEW_RESULTS: [
                CallbackQueryHandler(view_records, pattern="^view_records$"),
            ],
            PAYMENT_SCREEN: [
                CallbackQueryHandler(choose_plan, pattern="^choose_plan$"),
                CallbackQueryHandler(view_records, pattern="^view_records$"),
                CallbackQueryHandler(process_plan_selection, pattern="^plan_(100|199|399)$"),
            ],
            WAITING_SCREENSHOT: [
                MessageHandler(filters.PHOTO | filters.Document.ALL, receive_payment_screenshot),
                CallbackQueryHandler(choose_plan, pattern="^choose_plan$"),
            ],
        },
        fallbacks=[CommandHandler("start", start)],
    )
    
    # Регистрация обработчиков
    application.add_handler(conv_handler)
    
    # Регистрация обработчика ошибок
    application.add_error_handler(error_handler)
    
    # Запуск бота
    logger.info("🚀 Бот запущен!")
    try:
        application.run_polling(allowed_updates=Update.ALL_TYPES)
    except KeyboardInterrupt:
        logger.info("Получен сигнал остановки (Ctrl+C)")
    except Exception as e:
        logger.error(f"Критическая ошибка при запуске бота: {e}", exc_info=e)
    finally:
        remove_pid_file()
        logger.info("Бот остановлен")


if __name__ == "__main__":
    main()
