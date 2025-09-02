#!/bin/bash
# Скрипт установки бота

echo "📦 Установка бота управления сменами..."

python3 -m venv venv
source venv/bin/activate

pip install -r requirements.txt

python -c "
from database import db
import asyncio
async def init():
    await db.init_db()
asyncio.run(init())
"

echo "✅ Установка завершена!"
echo "📝 Не забудьте настроить файл .env"
echo "🚀 Запуск: python main.py"