import os
from dotenv import load_dotenv

load_dotenv()

# Токен бота Telegram
BOT_TOKEN = os.getenv('BOT_TOKEN', 'YOUR_BOT_TOKEN_HERE')

# ID чата для уведомлений (должен начинаться с -100 для супергрупп)
NOTIFICATION_CHAT_ID = os.getenv('NOTIFICATION_CHAT_ID', '-1001234567890')

# ID администратора бота
ADMIN_ID = os.getenv('ADMIN_ID', '123456789')

# Настройки базы данных
DATABASE_NAME = os.getenv('DATABASE_NAME', 'bot.db')

# Настройки callback сервера
CALLBACK_HOST = os.getenv('CALLBACK_HOST', '0.0.0.0')
CALLBACK_PORT = int(os.getenv('CALLBACK_PORT', '8080'))
CALLBACK_URL = os.getenv('CALLBACK_URL', 'http://localhost:8080/callback')

# Настройки автоматических уведомлений
AUTO_NOTIFICATION_INTERVAL = int(os.getenv('AUTO_NOTIFICATION_INTERVAL', '3600'))  # секунды (1 час)
ENABLE_AUTO_NOTIFICATIONS = os.getenv('ENABLE_AUTO_NOTIFICATIONS', 'True').lower() == 'true'

# Время смен (для автоматического определения дня/ночи)
DAY_SHIFT_START = int(os.getenv('DAY_SHIFT_START', '9'))  # 9:00
DAY_SHIFT_END = int(os.getenv('DAY_SHIFT_END', '21'))    # 21:00

# Логирование
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
LOG_FILE = os.getenv('LOG_FILE', 'bot.log')

# Проверка обязательных переменных
if BOT_TOKEN == 'YOUR_BOT_TOKEN_HERE':
    raise ValueError("BOT_TOKEN не установлен! Проверьте файл .env")

if NOTIFICATION_CHAT_ID == '-1001234567890':
    print("⚠️  ВНИМАНИЕ: NOTIFICATION_CHAT_ID не установлен. Уведомления не будут работать!")

# Валидация порта
if not (1 <= CALLBACK_PORT <= 65535):
    raise ValueError(f"Неверный порт: {CALLBACK_PORT}. Должен быть от 1 до 65535")