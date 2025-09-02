from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from aiogram.utils.callback_data import CallbackData
from database import db
from utils import get_current_shift_type
import logging

logger = logging.getLogger(__name__)

# Callback data для инлайн кнопок
shift_cb = CallbackData('shift', 'action', 'type')
stats_cb = CallbackData('stats', 'type')
admin_cb = CallbackData('admin', 'action')
navigation_cb = CallbackData('nav', 'page', 'type')

async def get_main_keyboard(user_id: int) -> InlineKeyboardMarkup:
    """Основная клавиатура управления сменами"""
    try:
        keyboard = InlineKeyboardMarkup(row_width=2)
        
        # Получаем статусы смен
        day_shift = await db.get_shift_status('day')
        night_shift = await db.get_shift_status('night')
        
        # Проверяем, работает ли пользователь уже в какой-то смене
        user_active_shifts = await db._fetchall(
            "SELECT type FROM shifts WHERE user_id = ? AND status = 'active'",
            (user_id,)
        )
        user_has_active_shift = len(user_active_shifts) > 0
        
        # Кнопки для дневной смены
        day_btn_text = "🌅 День"
        if day_shift and day_shift[5] == 'active':
            if day_shift[1] == user_id:  # Это смена пользователя
                day_btn_text = "🌅 Закончить день"
                keyboard.add(InlineKeyboardButton(day_btn_text, callback_data=shift_cb.new(action="end", type="day")))
            else:  # Смена занята другим пользователем
                day_btn_text = "🌅 Занято"
                keyboard.add(InlineKeyboardButton(day_btn_text, callback_data="shift_busy"))
        else:  # Смена свободна
            if not user_has_active_shift:  # Пользователь не занят в другой смене
                keyboard.add(InlineKeyboardButton(day_btn_text, callback_data=shift_cb.new(action="start", type="day")))
            else:  # Пользователь уже в другой смене
                keyboard.add(InlineKeyboardButton(day_btn_text, callback_data="shift_already_working"))
        
        # Кнопки для ночной смены
        night_btn_text = "🌃 Ночь"
        if night_shift and night_shift[5] == 'active':
            if night_shift[1] == user_id:  # Это смена пользователя
                night_btn_text = "🌃 Закончить ночь"
                keyboard.add(InlineKeyboardButton(night_btn_text, callback_data=shift_cb.new(action="end", type="night")))
            else:  # Смена занята другим пользователем
                night_btn_text = "🌃 Занято"
                keyboard.add(InlineKeyboardButton(night_btn_text, callback_data="shift_busy"))
        else:  # Смена свободна
            if not user_has_active_shift:  # Пользователь не занят в другой смене
                keyboard.add(InlineKeyboardButton(night_btn_text, callback_data=shift_cb.new(action="start", type="night")))
            else:  # Пользователь уже в другой смене
                keyboard.add(InlineKeyboardButton(night_btn_text, callback_data="shift_already_working"))
        
        # Разделитель
        keyboard.row()
        
        # Кнопки статистики
        keyboard.row(
            InlineKeyboardButton("📊 Моя статистика", callback_data=stats_cb.new(type="my")),
            InlineKeyboardButton("🏆 Общая статистика", callback_data=stats_cb.new(type="global"))
        )
        
        # Дополнительные кнопки
        keyboard.row(
            InlineKeyboardButton("📋 История смен", callback_data=stats_cb.new(type="history")),
            InlineKeyboardButton("📡 Callback info", callback_data=stats_cb.new(type="callback"))
        )
        
        # Кнопка обновления
        keyboard.row(InlineKeyboardButton("🔄 Обновить", callback_data="refresh_main"))
        
        return keyboard
        
    except Exception as e:
        logger.error(f"Ошибка создания основной клавиатуры: {e}")
        return get_error_keyboard()

async def get_stats_keyboard(stats_type: str = "main") -> InlineKeyboardMarkup:
    """Клавиатура для раздела статистики"""
    keyboard = InlineKeyboardMarkup()
    
    if stats_type == "my":
        keyboard.row(
            InlineKeyboardButton("📈 Детальная статистика", callback_data=stats_cb.new(type="my_detailed")),
            InlineKeyboardButton("📋 История смен", callback_data=stats_cb.new(type="my_history"))
        )
    
    elif stats_type == "global":
        keyboard.row(
            InlineKeyboardButton("🏅 Топ по депозитам", callback_data=stats_cb.new(type="top_deposits")),
            InlineKeyboardButton("👥 Топ по пользователям", callback_data=stats_cb.new(type="top_users"))
        )
        keyboard.row(
            InlineKeyboardButton("🔢 Топ по сменам", callback_data=stats_cb.new(type="top_shifts")),
            InlineKeyboardButton("💬 Топ по сообщениям", callback_data=stats_cb.new(type="top_messages"))
        )
    
    # Кнопка назад
    keyboard.row(InlineKeyboardButton("🔙 Назад", callback_data="back_to_main"))
    
    return keyboard

async def get_history_keyboard(history_type: str = "global", page: int = 0, has_next: bool = False) -> InlineKeyboardMarkup:
    """Клавиатура для навигации по истории"""
    keyboard = InlineKeyboardMarkup()
    
    # Кнопки навигации
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton("⬅️ Назад", callback_data=navigation_cb.new(page=page-1, type=history_type)))
    
    if has_next:
        nav_buttons.append(InlineKeyboardButton("Вперед ➡️", callback_data=navigation_cb.new(page=page+1, type=history_type)))
    
    if nav_buttons:
        keyboard.row(*nav_buttons)
    
    # Кнопка назад
    if history_type.startswith('my_'):
        keyboard.row(InlineKeyboardButton("🔙 К моей статистике", callback_data=stats_cb.new(type="my")))
    else:
        keyboard.row(InlineKeyboardButton("🔙 К общей статистике", callback_data=stats_cb.new(type="global")))
    
    keyboard.row(InlineKeyboardButton("🏠 Главное меню", callback_data="back_to_main"))
    
    return keyboard

def get_back_keyboard(target: str = "main") -> InlineKeyboardMarkup:
    """Простая клавиатура с кнопкой назад"""
    keyboard = InlineKeyboardMarkup()
    
    if target == "main":
        keyboard.add(InlineKeyboardButton("🔙 Назад", callback_data="back_to_main"))
    elif target == "stats":
        keyboard.add(InlineKeyboardButton("🔙 К статистике", callback_data=stats_cb.new(type="main")))
    
    return keyboard

def get_admin_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура администратора"""
    keyboard = InlineKeyboardMarkup()
    
    keyboard.row(
        InlineKeyboardButton("📊 Статистика системы", callback_data=admin_cb.new(action="system_stats")),
        InlineKeyboardButton("🔄 Перезагрузить бота", callback_data=admin_cb.new(action="restart"))
    )
    
    keyboard.row(
        InlineKeyboardButton("🗄️ Экспорт данных", callback_data=admin_cb.new(action="export")),
        InlineKeyboardButton("⚙️ Настройки", callback_data=admin_cb.new(action="settings"))
    )
    
    keyboard.row(InlineKeyboardButton("🏠 Главное меню", callback_data="back_to_main"))
    
    return keyboard

def get_confirmation_keyboard(action: str, data: str = "") -> InlineKeyboardMarkup:
    """Клавиатура подтверждения действий"""
    keyboard = InlineKeyboardMarkup(row_width=2)
    
    keyboard.add(
        InlineKeyboardButton("✅ Да", callback_data=f"confirm_{action}_{data}"),
        InlineKeyboardButton("❌ Нет", callback_data="cancel_action")
    )
    
    return keyboard

def get_quick_reply_keyboard() -> ReplyKeyboardMarkup:
    """Быстрая reply-клавиатура для основных команд"""
    keyboard = ReplyKeyboardMarkup(resize_keyboard=True, selective=True)
    
    keyboard.row(
        KeyboardButton("/smena"),
        KeyboardButton("/stats")
    )
    
    keyboard.row(
        KeyboardButton("/callback_info"),
        KeyboardButton("/help")
    )
    
    return keyboard

def get_error_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура для ошибок"""
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("🔄 Попробовать снова", callback_data="refresh_main"))
    keyboard.add(InlineKeyboardButton("🏠 Главное меню", callback_data="back_to_main"))
    return keyboard

async def get_shift_suggest_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура с предложением взять текущую смену"""
    current_shift_type = get_current_shift_type()
    shift_name = "🌅 День" if current_shift_type == "day" else "🌃 Ночь"
    
    keyboard = InlineKeyboardMarkup()
    keyboard.add(
        InlineKeyboardButton(f"✅ Взять {shift_name}", callback_data=shift_cb.new(action="start", type=current_shift_type)),
        InlineKeyboardButton("❌ Отмена", callback_data="cancel_suggestion")
    )
    
    return keyboard

def get_cancel_keyboard() -> InlineKeyboardMarkup:
    """Простая клавиатура с кнопкой отмены"""
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("❌ Отмена", callback_data="cancel_action"))
    return keyboard

# Фабрика callback данных для сложных действий
class CallbackFactory:
    @staticmethod
    def create_shift_action(action: str, shift_type: str) -> str:
        return f"shift_{action}_{shift_type}"
    
    @staticmethod
    def create_stats_action(action: str, page: int = 0) -> str:
        return f"stats_{action}_{page}"
    
    @staticmethod
    def parse_callback_data(data: str) -> dict:
        try:
            parts = data.split('_')
            if len(parts) >= 2:
                return {'type': parts[0], 'action': parts[1], 'data': '_'.join(parts[2:]) if len(parts) > 2 else None}
            return {'type': data, 'action': None, 'data': None}
        except Exception:
            return {'type': data, 'action': None, 'data': None}

# Упрощенные клавиатуры для часто используемых действий
def get_simple_main_keyboard() -> InlineKeyboardMarkup:
    """Упрощенная основная клавиатура"""
    return InlineKeyboardMarkup().add(
        InlineKeyboardButton("🏠 Главное меню", callback_data="back_to_main")
    )

def get_refresh_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура с кнопкой обновления"""
    return InlineKeyboardMarkup().add(
        InlineKeyboardButton("🔄 Обновить", callback_data="refresh_current")
    )

async def create_dynamic_keyboard(buttons: list, row_width: int = 2) -> InlineKeyboardMarkup:
    """Создание динамической клавиатуры из списка кнопок"""
    keyboard = InlineKeyboardMarkup(row_width=row_width)
    
    for button in buttons:
        if isinstance(button, list):
            keyboard.row(*[InlineKeyboardButton(text, callback_data=cb) for text, cb in button])
        else:
            keyboard.add(InlineKeyboardButton(button['text'], callback_data=button['callback']))
    
    return keyboard