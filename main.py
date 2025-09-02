import logging
import asyncio
from aiogram import Bot, Dispatcher, types, executor
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.contrib.fsm_storage.memory import MemoryStorage
from aiogram.utils.exceptions import BotBlocked, ChatNotFound, TelegramAPIError
from aiogram.dispatcher.filters import Command
from aiogram.dispatcher import FSMContext
from aiogram.dispatcher.filters.state import State, StatesGroup

from config import BOT_TOKEN, NOTIFICATION_CHAT_ID, ADMIN_ID, ENABLE_AUTO_NOTIFICATIONS, AUTO_NOTIFICATION_INTERVAL
from database import db
from keyboards import get_main_keyboard, get_back_keyboard, get_stats_keyboard, get_history_keyboard, get_quick_reply_keyboard, get_cancel_keyboard, get_shift_suggest_keyboard
from utils import format_time, format_shift_status, get_shift_name, format_stats_message, format_shift_notification, parse_user_id_from_command, format_callback_info
from callback_server import callback_server, setup_callback_server, shutdown_callback_server

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('bot.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Инициализация бота
bot = Bot(token=BOT_TOKEN, parse_mode='HTML')
storage = MemoryStorage()
dp = Dispatcher(bot, storage=storage)

# Состояния FSM
class ShiftStates(StatesGroup):
    waiting_for_confirmation = State()

# Глобальные задачи
notification_task = None

# ===== ОБРАБОТЧИКИ КОМАНД =====

@dp.message_handler(commands=['start', 'help'])
async def cmd_start(message: types.Message):
    """Обработчик команд /start и /help"""
    try:
        await db.create_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
        
        welcome_text = (
            "🤖 <b>Бот управления сменами поддержки</b>\n\n"
            "📋 <b>Доступные команды:</b>\n"
            "/smena - Управление сменами\n"
            "/stats - Моя статистика\n"
            "/callback_info - Информация о callback\n"
            "/help - Эта справка\n\n"
            "⚡ <b>Быстрые действия:</b>\n"
            "Используйте кнопки ниже для быстрого доступа к функциям"
        )
        
        await message.answer(welcome_text, reply_markup=get_quick_reply_keyboard())
        
    except Exception as e:
        logger.error(f"Ошибка в команде start: {e}")
        await message.answer("❌ Произошла ошибка при запуске бота")

@dp.message_handler(commands=['smena'])
async def cmd_smena(message: types.Message):
    """Обработчик команды /smena"""
    try:
        await db.create_user(message.from_user.id, message.from_user.username, message.from_user.full_name)
        
        day_shift = await db.get_shift_status('day')
        night_shift = await db.get_shift_status('night')
        
        text = "📊 <b>Статус смен:</b>\n\n"
        text += f"<b>🌅 День</b>: {format_shift_status(day_shift)}\n"
        text += f"<b>🌃 Ночь</b>: {format_shift_status(night_shift)}\n\n"
        
        # Добавляем информацию о callback сервере
        active_shift = await db.get_active_shift_info()
        if active_shift:
            text += "📡 <b>Callback сервер активен</b>\n"
            text += f"✅ События привязываются к смене: {get_shift_name(active_shift[0])}\n\n"
        
        text += "Выберите действие:"
        
        reply_markup = await get_main_keyboard(message.from_user.id)
        await message.answer(text, reply_markup=reply_markup)
        
    except Exception as e:
        logger.error(f"Ошибка в команде smena: {e}")
        await message.answer("❌ Произошла ошибка при получении статуса смен")

@dp.message_handler(commands=['stats'])
async def cmd_stats(message: types.Message):
    """Обработчик команды /stats"""
    try:
        stats = await db.get_user_stats(message.from_user.id)
        if stats:
            text = format_stats_message({
                'total_shifts': stats[6],
                'total_deposits': stats[3],
                'total_new_users': stats[4],
                'total_messages': stats[5],
                'total_shift_seconds': stats[7]
            }, "Ваша статистика")
        else:
            text = "📊 <b>Ваша статистика:</b>\n\nСтатистика не найдена"
        
        reply_markup = await get_stats_keyboard("my")
        await message.answer(text, reply_markup=reply_markup)
        
    except Exception as e:
        logger.error(f"Ошибка в команде stats: {e}")
        await message.answer("❌ Произошла ошибка при получении статистики")

@dp.message_handler(commands=['callback_info'])
async def cmd_callback_info(message: types.Message):
    """Обработчик команды /callback_info"""
    try:
        active_shift = await db.get_active_shift_info()
        from config import CALLBACK_URL
        text = format_callback_info(active_shift, CALLBACK_URL)
        await message.answer(text, reply_markup=get_back_keyboard())
        
    except Exception as e:
        logger.error(f"Ошибка в команде callback_info: {e}")
        await message.answer("❌ Произошла ошибка при получении информации о callback")

@dp.message_handler(Command('smena_'))
async def cmd_user_stats(message: types.Message):
    """Обработчик команды /smena_123456 для статистики пользователя"""
    try:
        user_id = parse_user_id_from_command(message.text)
        if not user_id:
            await message.answer("❌ Неверный формат команды. Используйте: /smena_123456")
            return
        
        stats = await db.get_user_stats(user_id)
        if stats:
            text = format_stats_message({
                'total_shifts': stats[6],
                'total_deposits': stats[3],
                'total_new_users': stats[4],
                'total_messages': stats[5],
                'total_shift_seconds': stats[7]
            }, f"Статистика пользователя ID: {user_id}")
        else:
            text = f"❌ Статистика для пользователя ID: {user_id} не найдена"
        
        await message.answer(text, reply_markup=get_back_keyboard())
        
    except Exception as e:
        logger.error(f"Ошибка в команде smena_: {e}")
        await message.answer("❌ Произошла ошибка при получении статистики пользователя")

# ===== ОБРАБОТЧИКИ CALLBACK =====

@dp.callback_query_handler(lambda c: c.data.startswith('shift_'))
async def process_shift_actions(callback_query: types.CallbackQuery):
    """Обработчик действий с сменами"""
    try:
        data = callback_query.data.split('_')
        if len(data) < 3:
            await callback_query.answer("❌ Неверный формат команды")
            return
        
        action = data[1]
        shift_type = data[2]
        user_id = callback_query.from_user.id
        
        if action == 'start':
            success, message = await db.take_shift(user_id, shift_type)
            if success:
                # Отправляем уведомление в общий чат
                notification_text = format_shift_notification(
                    callback_query.from_user.username, 
                    shift_type, 
                    'start'
                )
                try:
                    await bot.send_message(NOTIFICATION_CHAT_ID, notification_text)
                except Exception as e:
                    logger.error(f"Ошибка отправки уведомления: {e}")
                
                await callback_query.answer("✅ Смена начата!")
            else:
                await callback_query.answer(f"❌ {message}")
        
        elif action == 'end':
            success, result = await db.end_shift(user_id, shift_type)
            if success:
                # Отправляем уведомление в общий чат
                notification_text = format_shift_notification(
                    callback_query.from_user.username,
                    shift_type,
                    'end',
                    result
                )
                try:
                    await bot.send_message(NOTIFICATION_CHAT_ID, notification_text)
                except Exception as e:
                    logger.error(f"Ошибка отправки уведомления: {e}")
                
                await callback_query.answer("✅ Смена завершена!")
            else:
                await callback_query.answer(f"❌ {result}")
        
        # Обновляем сообщение
        await update_main_message(callback_query.message, user_id)
        
    except Exception as e:
        logger.error(f"Ошибка обработки действия смены: {e}")
        await callback_query.answer("❌ Произошла ошибка")

@dp.callback_query_handler(lambda c: c.data.startswith('stats_'))
async def process_stats_actions(callback_query: types.CallbackQuery):
    """Обработчик действий со статистикой"""
    try:
        data = callback_query.data.split('_')
        stats_type = data[1] if len(data) > 1 else "main"
        user_id = callback_query.from_user.id
        
        if stats_type == 'my':
            stats = await db.get_user_stats(user_id)
            if stats:
                text = format_stats_message({
                    'total_shifts': stats[6],
                    'total_deposits': stats[3],
                    'total_new_users': stats[4],
                    'total_messages': stats[5],
                    'total_shift_seconds': stats[7]
                }, "Ваша статистика")
            else:
                text = "📊 <b>Ваша статистика:</b>\n\nСтатистика не найдена"
            
            reply_markup = await get_stats_keyboard("my")
            await callback_query.message.edit_text(text, reply_markup=reply_markup)
        
        elif stats_type == 'global':
            stats = await db.get_global_stats()
            text = format_stats_message({
                'total_shifts': stats[3],
                'total_deposits': stats[0],
                'total_new_users': stats[1],
                'total_messages': stats[2],
                'total_shift_seconds': stats[4]
            }, "Общая статистика")
            
            reply_markup = await get_stats_keyboard("global")
            await callback_query.message.edit_text(text, reply_markup=reply_markup)
        
        elif stats_type == 'history':
            history = await db.get_shift_history(user_id, 5)
            text = "📋 <b>Ваша история смен:</b>\n\n"
            if history:
                for i, shift in enumerate(history, 1):
                    text += f"{i}. {get_shift_name(shift[0])} - {format_time((shift[2] - shift[1]).total_seconds() if shift[2] else 0)}\n"
            else:
                text += "История смен не найдена"
            
            reply_markup = await get_history_keyboard("my_history", 0, False)
            await callback_query.message.edit_text(text, reply_markup=reply_markup)
        
        elif stats_type == 'callback':
            active_shift = await db.get_active_shift_info()
            from config import CALLBACK_URL
            text = format_callback_info(active_shift, CALLBACK_URL)
            await callback_query.message.edit_text(text, reply_markup=get_back_keyboard())
        
        await callback_query.answer()
        
    except Exception as e:
        logger.error(f"Ошибка обработки статистики: {e}")
        await callback_query.answer("❌ Произошла ошибка")

@dp.callback_query_handler(lambda c: c.data == 'back_to_main')
async def process_back_to_main(callback_query: types.CallbackQuery):
    """Обработчик возврата в главное меню"""
    try:
        await update_main_message(callback_query.message, callback_query.from_user.id)
        await callback_query.answer()
    except Exception as e:
        logger.error(f"Ошибка возврата в главное меню: {e}")
        await callback_query.answer("❌ Произошла ошибка")

@dp.callback_query_handler(lambda c: c.data == 'refresh_main')
async def process_refresh(callback_query: types.CallbackQuery):
    """Обработчик обновления главного меню"""
    try:
        await update_main_message(callback_query.message, callback_query.from_user.id)
        await callback_query.answer("✅ Обновлено")
    except Exception as e:
        logger.error(f"Ошибка обновления: {e}")
        await callback_query.answer("❌ Произошла ошибка")

# ===== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ =====

async def update_main_message(message: types.Message, user_id: int):
    """Обновление главного сообщения"""
    try:
        day_shift = await db.get_shift_status('day')
        night_shift = await db.get_shift_status('night')
        
        text = "📊 <b>Статус смен:</b>\n\n"
        text += f"<b>🌅 День</b>: {format_shift_status(day_shift)}\n"
        text += f"<b>🌃 Ночь</b>: {format_shift_status(night_shift)}\n\n"
        
        active_shift = await db.get_active_shift_info()
        if active_shift:
            text += "📡 <b>Callback сервер активен</b>\n"
            text += f"✅ События привязываются к смене: {get_shift_name(active_shift[0])}\n\n"
        
        text += "Выберите действие:"
        
        reply_markup = await get_main_keyboard(user_id)
        await message.edit_text(text, reply_markup=reply_markup)
        
    except Exception as e:
        logger.error(f"Ошибка обновления сообщения: {e}")

async def send_hourly_notifications():
    """Отправка ежечасных уведомлений"""
    if not ENABLE_AUTO_NOTIFICATIONS:
        return
    
    try:
        active_shift = await db.get_active_shift_info()
        if not active_shift:
            return
        
        shift_type, username, start_time, deposits, new_users, messages = active_shift
        start_dt = datetime.fromisoformat(start_time)
        duration = datetime.now() - start_dt
        
        notification_text = format_shift_notification(
            username,
            shift_type,
            'hourly',
            {
                'duration': int(duration.total_seconds()),
                'deposits': deposits or 0,
                'new_users': new_users or 0,
                'messages': messages or 0
            }
        )
        
        await bot.send_message(NOTIFICATION_CHAT_ID, notification_text)
        logger.info(f"Отправлено ежечасное уведомление для смены {shift_type}")
        
    except Exception as e:
        logger.error(f"Ошибка отправки ежечасного уведомления: {e}")

async def scheduled_notifications():
    """Планировщик уведомлений"""
    while True:
        try:
            await asyncio.sleep(AUTO_NOTIFICATION_INTERVAL)
            await send_hourly_notifications()
        except Exception as e:
            logger.error(f"Ошибка в планировщике уведомлений: {e}")
            await asyncio.sleep(60)  # Пауза при ошибке

# ===== ОБРАБОТЧИКИ ОШИБОК =====

@dp.errors_handler()
async def errors_handler(update: types.Update, exception: Exception):
    """Глобальный обработчик ошибок"""
    try:
        if isinstance(exception, BotBlocked):
            logger.warning(f"Бот заблокирован пользователем: {update}")
        elif isinstance(exception, ChatNotFound):
            logger.warning(f"Чат не найден: {update}")
        elif isinstance(exception, TelegramAPIError):
            logger.error(f"Ошибка Telegram API: {exception}")
        else:
            logger.error(f"Необработанное исключение: {exception}")
        
        # Уведомляем администратора о критических ошибках
        if ADMIN_ID and not isinstance(exception, (BotBlocked, ChatNotFound)):
            try:
                await bot.send_message(
                    ADMIN_ID,
                    f"⚠️ <b>Произошла ошибка:</b>\n\n<code>{str(exception)[:1000]}</code>"
                )
            except:
                pass
                
    except Exception as e:
        logger.error(f"Ошибка в обработчике ошибок: {e}")
    
    return True

# ===== ЗАПУСК И ОСТАНОВКА =====

async def on_startup(dp: Dispatcher):
    """Действия при запуске бота"""
    try:
        logger.info("🤖 Запуск бота управления сменами...")
        
        # Инициализация базы данных
        await db.init_db()
        logger.info("✅ База данных инициализирована")
        
        # Запуск callback сервера
        callback_success = await setup_callback_server()
        if callback_success:
            logger.info("✅ Callback сервер запущен")
        else:
            logger.error("❌ Не удалось запустить callback сервер")
        
        # Запуск планировщика уведомлений
        if ENABLE_AUTO_NOTIFICATIONS:
            global notification_task
            notification_task = asyncio.create_task(scheduled_notifications())
            logger.info("✅ Планировщик уведомлений запущен")
        
        # Уведомление администратора
        if ADMIN_ID:
            try:
                await bot.send_message(ADMIN_ID, "✅ Бот успешно запущен и готов к работе!")
            except Exception as e:
                logger.error(f"Не удалось отправить уведомление администратору: {e}")
        
        logger.info("✅ Бот успешно запущен!")
        
    except Exception as e:
        logger.error(f"❌ Ошибка при запуске бота: {e}")
        raise

async def on_shutdown(dp: Dispatcher):
    """Действия при остановке бота"""
    try:
        logger.info("🛑 Остановка бота...")
        
        # Остановка планировщика уведомлений
        if notification_task:
            notification_task.cancel()
            logger.info("✅ Планировщик уведомлений остановлен")
        
        # Остановка callback сервера
        await shutdown_callback_server()
        logger.info("✅ Callback сервер остановлен")
        
        # Закрытие соединений
        await dp.storage.close()
        await dp.storage.wait_closed()
        await bot.close()
        
        logger.info("✅ Бот успешно остановлен")
        
    except Exception as e:
        logger.error(f"❌ Ошибка при остановке бота: {e}")

# ===== ЗАПУСК ПРИЛОЖЕНИЯ =====

if __name__ == '__main__':
    try:
        # Запуск бота
        executor.start_polling(
            dp,
            skip_updates=True,
            on_startup=on_startup,
            on_shutdown=on_shutdown,
            timeout=60,
            relax=0.1
        )
    except KeyboardInterrupt:
        logger.info("🛑 Принудительная остановка бота")
    except Exception as e:
        logger.error(f"❌ Критическая ошибка: {e}")
    finally:
        # Гарантированная очистка ресурсов
        asyncio.run(on_shutdown(dp))