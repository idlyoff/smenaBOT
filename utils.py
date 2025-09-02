import datetime
import logging
from typing import Optional, Dict, Any, Tuple
import json
from config import DAY_SHIFT_START, DAY_SHIFT_END

logger = logging.getLogger(__name__)

def format_time(seconds: int) -> str:
    """Форматирование времени из секунд в читаемый вид"""
    try:
        if not seconds or seconds <= 0:
            return "0м"
        
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        seconds = seconds % 60
        
        if hours > 0:
            return f"{hours}ч {minutes}м"
        elif minutes > 0:
            return f"{minutes}м {seconds}с"
        else:
            return f"{seconds}с"
    except Exception as e:
        logger.error(f"Ошибка форматирования времени: {e}")
        return "0м"

def format_shift_status(shift: Optional[Tuple]) -> str:
    """Форматирование статуса смены для отображения"""
    if not shift:
        return "❓ Ошибка данных"
    
    try:
        status = shift[5]  # status field
        username = shift[6]  # username field
        start_time = shift[3]  # start_time field
        
        if status == 'active' and username and start_time:
            start_dt = datetime.datetime.fromisoformat(start_time)
            duration = datetime.datetime.now() - start_dt
            hours = int(duration.total_seconds() // 3600)
            minutes = int((duration.total_seconds() % 3600) // 60)
            return f"🟢 @{username} ({hours}ч {minutes}м)"
        elif status == 'finished':
            return "✅ Завершена"
        else:
            return "🆓 Свободна"
    except Exception as e:
        logger.error(f"Ошибка форматирования статуса смены: {e}")
        return "❓ Ошибка"

def get_shift_name(shift_type: str) -> str:
    """Получение читаемого названия смены"""
    shift_names = {
        'day': '🌅 День',
        'night': '🌃 Ночь'
    }
    return shift_names.get(shift_type, '❓ Неизвестно')

def get_current_shift_type() -> str:
    """Определение текущего типа смены по времени"""
    try:
        now = datetime.datetime.now().hour
        if DAY_SHIFT_START <= now < DAY_SHIFT_END:
            return 'day'
        else:
            return 'night'
    except Exception as e:
        logger.error(f"Ошибка определения типа смены: {e}")
        return 'day'

def format_stats_message(stats: Dict[str, Any], title: str = "Статистика") -> str:
    """Форматирование сообщения со статистикой"""
    try:
        text = f"📊 <b>{title}:</b>\n\n"
        
        if 'duration' in stats:
            text += f"⏱ <b>Время работы:</b> {format_time(stats['duration'])}\n"
        if 'deposits' in stats:
            text += f"💳 <b>Депозиты:</b> {stats['deposits']}\n"
        if 'new_users' in stats:
            text += f"👥 <b>Новые пользователи:</b> {stats['new_users']}\n"
        if 'messages' in stats:
            text += f"💬 <b>Сообщения:</b> {stats['messages']}\n"
        if 'total_shifts' in stats:
            text += f"🔢 <b>Всего смен:</b> {stats['total_shifts']}\n"
        if 'total_shift_seconds' in stats:
            text += f"⏰ <b>Общее время:</b> {format_time(stats['total_shift_seconds'])}\n"
        
        return text
    except Exception as e:
        logger.error(f"Ошибка форматирования статистики: {e}")
        return "❌ Ошибка форматирования статистики"

def format_shift_notification(username: str, shift_type: str, action: str, 
                            stats: Optional[Dict[str, Any]] = None) -> str:
    """Форматирование уведомления о смене"""
    try:
        shift_name = get_shift_name(shift_type)
        
        if action == 'start':
            return f"📢 Смена \"{shift_name}\" принята @{username}."
        elif action == 'end' and stats:
            return (
                f"✅ @{username} завершил смену \"{shift_name}\".\n"
                f"⏱ Время в работе: {format_time(stats['duration'])}\n"
                f"💳 Депозиты: {stats['deposits']}\n"
                f"👥 Новые пользователи: {stats['new_users']}\n"
                f"💬 Сообщения: {stats['messages']}"
            )
        elif action == 'hourly' and stats:
            return (
                f"⏰ @{username} в смене \"{shift_name}\".\n"
                f"⏱ Время: {format_time(stats['duration'])}\n"
                f"💳 Депозиты: {stats['deposits']}\n"
                f"👥 Новые пользователи: {stats['new_users']}\n"
                f"💬 Сообщения: {stats['messages']}"
            )
        else:
            return f"ℹ️ Действие с сменой \"{shift_name}\": {action}"
    except Exception as e:
        logger.error(f"Ошибка форматирования уведомления: {e}")
        return "❌ Ошибка уведомления"

def parse_user_id_from_command(text: str) -> Optional[int]:
    """Парсинг ID пользователя из команды"""
    try:
        parts = text.split('_')
        if len(parts) >= 2 and parts[1].isdigit():
            return int(parts[1])
    except (ValueError, IndexError, AttributeError):
        pass
    return None

def safe_json_loads(json_str: str) -> Optional[Dict]:
    """Безопасная загрузка JSON"""
    try:
        return json.loads(json_str) if json_str else None
    except (json.JSONDecodeError, TypeError):
        return None

def get_time_until_next_hour() -> int:
    """Получение времени до следующего часа в секундах"""
    now = datetime.datetime.now()
    next_hour = (now.replace(minute=0, second=0, microsecond=0) + 
                datetime.timedelta(hours=1))
    return int((next_hour - now).total_seconds())

def format_callback_info(active_shift: Optional[Tuple], callback_url: str) -> str:
    """Форматирование информации о callback сервере"""
    text = "📡 <b>Информация о callback сервере:</b>\n\n"
    text += f"🌐 <b>URL:</b> <code>{callback_url}</code>\n"
    text += f"🟢 <b>Статус:</b> Активен\n\n"
    
    if active_shift:
        shift_type, username, start_time, deposits, new_users, messages = active_shift
        start_dt = datetime.datetime.fromisoformat(start_time)
        duration = datetime.datetime.now() - start_dt
        
        text += f"📋 <b>Текущая активная смена:</b> {get_shift_name(shift_type)}\n"
        text += f"👤 <b>Оператор:</b> @{username or 'нет'}\n"
        text += f"⏱ <b>Длительность:</b> {format_time(int(duration.total_seconds()))}\n"
        text += f"💳 <b>Депозиты:</b> {deposits or 0}\n"
        text += f"👥 <b>Новые пользователи:</b> {new_users or 0}\n"
        text += f"💬 <b>Сообщения:</b> {messages or 0}"
    else:
        text += "⚠️ <b>Нет активных смен.</b> События не будут записываться."
    
    return text

def validate_callback_data(data: Dict) -> Tuple[bool, str]:
    """Валидация данных callback"""
    try:
        if not isinstance(data, dict):
            return False, "Invalid data format"
        
        event_type = data.get('event')
        if not event_type or not isinstance(event_type, str):
            return False, "Missing or invalid event type"
        
        # Проверяем обязательные поля для разных событий
        if event_type == 'event_user_deposit':
            if 'amount' not in data or not isinstance(data.get('amount'), (int, float)):
                return False, "Missing or invalid amount for deposit"
        
        if event_type in ['event_new_user', 'event_user_deposit', 'event_user_message']:
            user_data = data.get('user', {})
            if not user_data or not isinstance(user_data, dict):
                return False, "Missing or invalid user data"
            
            if 'id' not in user_data or not isinstance(user_data.get('id'), int):
                return False, "Missing or invalid user ID"
        
        return True, "Valid"
    
    except Exception as e:
        return False, f"Validation error: {e}"

def get_shift_progress(start_time: str) -> Tuple[int, str]:
    """Получение прогресса смены"""
    try:
        start_dt = datetime.datetime.fromisoformat(start_time)
        duration = datetime.datetime.now() - start_dt
        total_seconds = int(duration.total_seconds())
        
        hours = total_seconds // 3600
        minutes = (total_seconds % 3600) // 60
        
        # Прогресс в процентах (условно, для 8-часовой смены)
        progress_percent = min(100, int((total_seconds / (8 * 3600)) * 100))
        progress_bar = "🟢" * (progress_percent // 20) + "⚪" * (5 - progress_percent // 20)
        
        return total_seconds, f"{progress_bar} {progress_percent}%"
    except Exception as e:
        logger.error(f"Ошибка расчета прогресса смены: {e}")
        return 0, "⚪⚪⚪⚪⚪ 0%"