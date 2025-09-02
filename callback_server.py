from aiohttp import web
import json
import logging
from datetime import datetime
from database import db
from utils import validate_callback_data, safe_json_loads
from config import CALLBACK_HOST, CALLBACK_PORT, ADMIN_ID
from aiogram import Bot
from config import BOT_TOKEN
import asyncio

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class CallbackServer:
    def __init__(self, host: str = CALLBACK_HOST, port: int = CALLBACK_PORT):
        self.host = host
        self.port = port
        self.bot = Bot(token=BOT_TOKEN) if BOT_TOKEN else None
        self.runner = None
        self.site = None

    async def send_admin_notification(self, message: str):
        """Отправка уведомления администратору"""
        try:
            if self.bot and ADMIN_ID:
                await self.bot.send_message(ADMIN_ID, message)
                logger.info(f"Уведомление отправлено администратору: {message}")
        except Exception as e:
            logger.error(f"Ошибка отправки уведомления администратору: {e}")

    async def handle_callback(self, request: web.Request) -> web.Response:
        """
        Основной обработчик callback запросов от API
        """
        try:
            # Логируем входящий запрос
            client_ip = request.remote
            logger.info(f"Callback запрос от {client_ip}")

            # Проверяем метод запроса
            if request.method != 'POST':
                logger.warning(f"Неверный метод запроса: {request.method}")
                return web.json_response(
                    {"error": "Method not allowed"}, 
                    status=405
                )

            # Проверяем Content-Type
            content_type = request.headers.get('Content-Type', '')
            if 'application/json' not in content_type:
                logger.warning(f"Неверный Content-Type: {content_type}")
                return web.json_response(
                    {"error": "Unsupported Media Type"}, 
                    status=415
                )

            # Читаем и парсим JSON
            try:
                data = await request.json()
            except json.JSONDecodeError as e:
                logger.error(f"Ошибка парсинга JSON: {e}")
                return web.json_response(
                    {"error": "Invalid JSON"}, 
                    status=400
                )

            # Валидируем данные
            is_valid, validation_msg = validate_callback_data(data)
            if not is_valid:
                logger.warning(f"Невалидные данные: {validation_msg}")
                await self.send_admin_notification(
                    f"⚠️ Получен невалидный callback:\n{validation_msg}"
                )
                return web.json_response(
                    {"error": validation_msg}, 
                    status=400
                )

            event_type = data['event']
            user_data = data.get('user', {})
            amount = data.get('amount', 0)
            metadata = data.get('metadata', {})

            user_id = user_data.get('id')
            username = user_data.get('username')
            full_name = user_data.get('full_name')

            logger.info(f"Обработка события: {event_type}, пользователь: {user_id}")

            # Обрабатываем разные типы событий
            if event_type == "event_test_callback":
                logger.info("✅ Тестовый callback успешно обработан")
                await self.send_admin_notification(
                    "✅ Тестовый callback успешно получен! "
                    "Интеграция с панелью работает корректно."
                )
                return web.json_response({
                    "status": "success", 
                    "message": "Test callback received"
                })

            elif event_type == "event_new_user":
                success = await db.add_event_from_callback(
                    event_type, user_id, amount, username, full_name, 
                    json.dumps(metadata) if metadata else None
                )
                if success:
                    logger.info(f"✅ Новый пользователь: {username} (ID: {user_id})")
                    await self.send_admin_notification(
                        f"👥 Новый пользователь: @{username}\n"
                        f"ID: {user_id}"
                    )
                else:
                    logger.warning("Новый пользователь, но нет активной смены")

            elif event_type == "event_user_deposit":
                success = await db.add_event_from_callback(
                    event_type, user_id, amount, username, full_name,
                    json.dumps(metadata) if metadata else None
                )
                if success:
                    logger.info(f"✅ Депозит: {amount} от пользователя {user_id}")
                    # Можно добавить уведомление о крупных депозитах
                    if amount >= 1000:  # Уведомляем о депозитах от 1000
                        await self.send_admin_notification(
                            f"💸 Крупный депозит: {amount}\n"
                            f"От: @{username}\n"
                            f"ID: {user_id}"
                        )
                else:
                    logger.warning("Депозит, но нет активной смены")

            elif event_type == "event_user_message":
                success = await db.add_event_from_callback(
                    event_type, user_id, amount, username, full_name,
                    json.dumps(metadata) if metadata else None
                )
                if success:
                    logger.info(f"✅ Сообщение от пользователя {user_id}")
                else:
                    logger.warning("Сообщение, но нет активной смены")

            elif event_type == "event_user_linked":
                # Логируем привязку промокода, но не добавляем в статистику смен
                logger.info(f"🔗 Промокод привязан пользователем {user_id}")
                await self.send_admin_notification(
                    f"🔗 Промокод привязан\n"
                    f"Пользователь: @{username}\n"
                    f"ID: {user_id}"
                )

            else:
                logger.warning(f"Неизвестный тип события: {event_type}")
                return web.json_response(
                    {"error": f"Unknown event type: {event_type}"}, 
                    status=400
                )

            return web.json_response({
                "status": "success",
                "event": event_type,
                "processed": True,
                "timestamp": datetime.now().isoformat()
            })

        except Exception as e:
            logger.error(f"Критическая ошибка обработки callback: {e}")
            await self.send_admin_notification(
                f"❌ Критическая ошибка в callback:\n{str(e)}"
            )
            return web.json_response(
                {"error": "Internal server error"}, 
                status=500
            )

    async def health_check(self, request: web.Request) -> web.Response:
        """Эндпоинт для проверки здоровья сервера"""
        return web.json_response({
            "status": "healthy",
            "timestamp": datetime.now().isoformat(),
            "service": "support_shift_bot_callback",
            "version": "1.0.0"
        })

    async def statistics_endpoint(self, request: web.Request) -> web.Response:
        """Эндпоинт для получения статистики callback сервера"""
        try:
            # Здесь можно добавить сбор статистики о обработанных запросах
            return web.json_response({
                "status": "success",
                "active": True,
                "callback_url": f"http://{self.host}:{self.port}/callback",
                "timestamp": datetime.now().isoformat()
            })
        except Exception as e:
            logger.error(f"Ошибка в statistics endpoint: {e}")
            return web.json_response({"error": str(e)}, status=500)

    async def start_server(self):
        """Запуск callback сервера"""
        try:
            app = web.Application()
            
            # Основные эндпоинты
            app.router.add_post('/callback', self.handle_callback)
            app.router.add_get('/health', self.health_check)
            app.router.add_get('/stats', self.statistics_endpoint)
            
            # Дополнительные эндпоинты для мониторинга
            app.router.add_get('/status', self.health_check)
            app.router.add_get('/info', self.statistics_endpoint)

            # Настройка CORS (если нужно)
            async def cors_middleware(app, handler):
                async def middleware_handler(request):
                    if request.method == 'OPTIONS':
                        return web.Response()
                    response = await handler(request)
                    response.headers.update({
                        'Access-Control-Allow-Origin': '*',
                        'Access-Control-Allow-Methods': 'POST, GET, OPTIONS',
                        'Access-Control-Allow-Headers': 'Content-Type'
                    })
                    return response
                return middleware_handler

            # Создаем runner и запускаем сервер
            self.runner = web.AppRunner(app)
            await self.runner.setup()
            
            self.site = web.TCPSite(self.runner, self.host, self.port)
            await self.site.start()
            
            logger.info(f"✅ Callback сервер запущен на {self.host}:{self.port}")
            logger.info(f"🌐 URL для панели: http://{self.host}:{self.port}/callback")
            
            await self.send_admin_notification(
                f"✅ Callback сервер запущен!\n"
                f"📍 Адрес: {self.host}:{self.port}\n"
                f"🌐 URL: http://{self.host}:{self.port}/callback"
            )

        except Exception as e:
            logger.error(f"❌ Ошибка запуска callback сервера: {e}")
            await self.send_admin_notification(
                f"❌ Не удалось запустить callback сервер:\n{str(e)}"
            )
            raise

    async def stop_server(self):
        """Остановка callback сервера"""
        try:
            if self.runner:
                await self.runner.cleanup()
                logger.info("✅ Callback сервер остановлен")
                
            if self.bot:
                await self.bot.close()
                
        except Exception as e:
            logger.error(f"Ошибка остановки callback сервера: {e}")

    async def restart_server(self):
        """Перезапуск callback сервера"""
        try:
            await self.stop_server()
            await asyncio.sleep(2)  # Пауза перед перезапуском
            await self.start_server()
        except Exception as e:
            logger.error(f"Ошибка перезапуска callback сервера: {e}")

# Глобальный экземпляр сервера
callback_server = CallbackServer()

async def setup_callback_server():
    """Настройка и запуск callback сервера"""
    try:
        await callback_server.start_server()
        return True
    except Exception as e:
        logger.error(f"Не удалось настроить callback сервер: {e}")
        return False

async def shutdown_callback_server():
    """Корректное завершение работы callback сервера"""
    try:
        await callback_server.stop_server()
    except Exception as e:
        logger.error(f"Ошибка завершения callback сервера: {e}")

# Тестовые функции для разработки
async def test_callback_handler():
    """Тестовая функция для проверки обработки callback"""
    test_data = {
        "event": "event_test_callback",
        "user": {
            "id": 123456789,
            "username": "test_user",
            "full_name": "Test User"
        },
        "amount": 100,
        "metadata": {"test": "data"}
    }
    
    return await callback_server.handle_callback(
        web.Request('POST', '/callback', json=test_data)
    )