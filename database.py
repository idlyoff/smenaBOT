import aiosqlite
import datetime
import logging
from typing import Optional, Tuple, Dict, Any, List
from config import DATABASE_NAME

logger = logging.getLogger(__name__)

class Database:
    def __init__(self, db_name: str = DATABASE_NAME):
        self.db_name = db_name

    async def _execute(self, query: str, params: tuple = ()) -> None:
        """Вспомогательный метод для выполнения запросов"""
        async with aiosqlite.connect(self.db_name) as db:
            await db.execute(query, params)
            await db.commit()

    async def _fetchone(self, query: str, params: tuple = ()) -> Optional[Tuple]:
        """Вспомогательный метод для получения одной строки"""
        async with aiosqlite.connect(self.db_name) as db:
            cursor = await db.execute(query, params)
            return await cursor.fetchone()

    async def _fetchall(self, query: str, params: tuple = ()) -> List[Tuple]:
        """Вспомогательный метод для получения всех строк"""
        async with aiosqlite.connect(self.db_name) as db:
            cursor = await db.execute(query, params)
            return await cursor.fetchall()

    async def init_db(self) -> None:
        """Инициализация базы данных"""
        try:
            # Таблица пользователей
            await self._execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY,
                    username TEXT,
                    full_name TEXT,
                    total_deposits INTEGER DEFAULT 0,
                    total_new_users INTEGER DEFAULT 0,
                    total_messages INTEGER DEFAULT 0,
                    total_shifts INTEGER DEFAULT 0,
                    total_shift_seconds INTEGER DEFAULT 0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Таблица смен
            await self._execute('''
                CREATE TABLE IF NOT EXISTS shifts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    type TEXT NOT NULL CHECK (type IN ('day', 'night')),
                    user_id INTEGER,
                    start_time DATETIME,
                    end_time DATETIME,
                    status TEXT NOT NULL DEFAULT 'free' CHECK (status IN ('active', 'finished', 'free')),
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
                )
            ''')
            
            # Таблица статистики смен
            await self._execute('''
                CREATE TABLE IF NOT EXISTS shift_stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    shift_id INTEGER NOT NULL,
                    deposits INTEGER DEFAULT 0,
                    new_users INTEGER DEFAULT 0,
                    messages INTEGER DEFAULT 0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (shift_id) REFERENCES shifts (id) ON DELETE CASCADE
                )
            ''')
            
            # Таблица событий
            await self._execute('''
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    shift_id INTEGER,
                    user_id INTEGER,
                    type TEXT NOT NULL CHECK (type IN (
                        'event_new_user', 'event_user_linked', 'event_user_message', 
                        'event_user_deposit', 'event_test_callback',
                        'shift_start', 'shift_end'
                    )),
                    amount INTEGER DEFAULT 0,
                    metadata TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (shift_id) REFERENCES shifts (id) ON DELETE SET NULL,
                    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
                )
            ''')
            
            # Индексы для улучшения производительности
            await self._execute('CREATE INDEX IF NOT EXISTS idx_shifts_status ON shifts(status)')
            await self._execute('CREATE INDEX IF NOT EXISTS idx_shifts_type ON shifts(type)')
            await self._execute('CREATE INDEX IF NOT EXISTS idx_events_timestamp ON events(timestamp)')
            await self._execute('CREATE INDEX IF NOT EXISTS idx_events_type ON events(type)')
            
            # Инициализируем смены если их нет
            await self._execute("INSERT OR IGNORE INTO shifts (type, status) VALUES ('day', 'free')")
            await self._execute("INSERT OR IGNORE INTO shifts (type, status) VALUES ('night', 'free')")
            
            logger.info("База данных успешно инициализирована")
            
        except Exception as e:
            logger.error(f"Ошибка инициализации базы данных: {e}")
            raise

    async def create_user(self, user_id: int, username: str, full_name: str) -> None:
        """Создание или обновление пользователя"""
        try:
            await self._execute(
                "INSERT OR REPLACE INTO users (id, username, full_name, updated_at) VALUES (?, ?, ?, ?)",
                (user_id, username, full_name, datetime.datetime.now().isoformat())
            )
        except Exception as e:
            logger.error(f"Ошибка создания пользователя {user_id}: {e}")

    async def get_user(self, user_id: int) -> Optional[Tuple]:
        """Получение пользователя по ID"""
        return await self._fetchone("SELECT * FROM users WHERE id = ?", (user_id,))

    async def get_shift_status(self, shift_type: str) -> Optional[Tuple]:
        """Получение статуса смены"""
        return await self._fetchone('''
            SELECT s.*, u.username, u.id as user_id 
            FROM shifts s 
            LEFT JOIN users u ON s.user_id = u.id 
            WHERE s.type = ?
        ''', (shift_type,))

    async def take_shift(self, user_id: int, shift_type: str) -> Tuple[bool, str]:
        """Взятие смены пользователем"""
        try:
            # Проверяем, не занята ли уже смена
            shift = await self._fetchone(
                "SELECT status, user_id FROM shifts WHERE type = ?", 
                (shift_type,)
            )
            
            if shift and shift[0] == 'active':
                return False, "Смена уже занята"
            
            # Проверяем, не работает ли пользователь уже в другой смене
            active_shift = await self._fetchone(
                "SELECT type FROM shifts WHERE user_id = ? AND status = 'active'", 
                (user_id,)
            )
            if active_shift:
                return False, f"Вы уже работаете в смене '{active_shift[0]}'"
            
            # Обновляем смену
            start_time = datetime.datetime.now().isoformat()
            await self._execute(
                "UPDATE shifts SET user_id = ?, start_time = ?, status = 'active', updated_at = ? WHERE type = ?",
                (user_id, start_time, start_time, shift_type)
            )
            
            # Создаем запись в статистике
            cursor = await self._fetchone("SELECT id FROM shifts WHERE type = ?", (shift_type,))
            shift_id = cursor[0] if cursor else None
            
            if shift_id:
                await self._execute(
                    "INSERT INTO shift_stats (shift_id) VALUES (?)",
                    (shift_id,)
                )
                
                # Записываем событие
                await self._execute(
                    "INSERT INTO events (shift_id, user_id, type, timestamp) VALUES (?, ?, ?, ?)",
                    (shift_id, user_id, 'shift_start', start_time)
                )
            
            return True, "Смена успешно начата"
            
        except Exception as e:
            logger.error(f"Ошибка взятия смены: {e}")
            return False, f"Ошибка: {e}"

    async def end_shift(self, user_id: int, shift_type: str) -> Tuple[bool, Any]:
        """Завершение смены"""
        try:
            # Проверяем, принадлежит ли смена пользователю
            shift = await self._fetchone(
                "SELECT id, user_id, start_time FROM shifts WHERE type = ? AND status = 'active'",
                (shift_type,)
            )
            
            if not shift or shift[1] != user_id:
                return False, "Вы не работаете в этой смене"
            
            # Вычисляем время работы
            end_time = datetime.datetime.now()
            start_time = datetime.datetime.fromisoformat(shift[2])
            duration = int((end_time - start_time).total_seconds())
            
            # Получаем статистику смены
            stats = await self._fetchone(
                "SELECT deposits, new_users, messages FROM shift_stats WHERE shift_id = ?",
                (shift[0],)
            )
            
            if not stats:
                stats = (0, 0, 0)
            
            # Обновляем общую статистику пользователя
            await self._execute('''
                UPDATE users SET 
                    total_deposits = total_deposits + ?,
                    total_new_users = total_new_users + ?,
                    total_messages = total_messages + ?,
                    total_shifts = total_shifts + 1,
                    total_shift_seconds = total_shift_seconds + ?,
                    updated_at = ?
                WHERE id = ?
            ''', (stats[0], stats[1], stats[2], duration, end_time.isoformat(), user_id))
            
            # Завершаем смену
            await self._execute(
                "UPDATE shifts SET end_time = ?, status = 'finished', updated_at = ? WHERE id = ?",
                (end_time.isoformat(), end_time.isoformat(), shift[0])
            )
            
            # Записываем событие
            await self._execute(
                "INSERT INTO events (shift_id, user_id, type, timestamp) VALUES (?, ?, ?, ?)",
                (shift[0], user_id, 'shift_end', end_time.isoformat())
            )
            
            return True, {
                'duration': duration,
                'deposits': stats[0],
                'new_users': stats[1],
                'messages': stats[2]
            }
            
        except Exception as e:
            logger.error(f"Ошибка завершения смены: {e}")
            return False, f"Ошибка: {e}"

    async def get_user_stats(self, user_id: int) -> Optional[Tuple]:
        """Получение статистики пользователя"""
        return await self._fetchone("SELECT * FROM users WHERE id = ?", (user_id,))

    async def get_global_stats(self) -> Tuple:
        """Получение глобальной статистики"""
        result = await self._fetchone('''
            SELECT 
                COALESCE(SUM(total_deposits), 0) as total_deposits,
                COALESCE(SUM(total_new_users), 0) as total_new_users,
                COALESCE(SUM(total_messages), 0) as total_messages,
                COALESCE(SUM(total_shifts), 0) as total_shifts,
                COALESCE(SUM(total_shift_seconds), 0) as total_seconds,
                COUNT(*) as total_users
            FROM users
        ''')
        return result or (0, 0, 0, 0, 0, 0)

    async def get_top_users(self, metric: str = 'total_deposits', limit: int = 10) -> List[Tuple]:
        """Получение топа пользователей"""
        valid_metrics = ['total_deposits', 'total_new_users', 'total_messages', 'total_shifts', 'total_shift_seconds']
        if metric not in valid_metrics:
            metric = 'total_deposits'
        
        return await self._fetchall(f'''
            SELECT id, username, {metric} 
            FROM users 
            WHERE {metric} > 0
            ORDER BY {metric} DESC 
            LIMIT ?
        ''', (limit,))

    async def add_event_from_callback(self, event_type: str, user_id: int = None, 
                                    amount: int = 0, username: str = None, 
                                    full_name: str = None, metadata: str = None) -> bool:
        """Добавление события из callback"""
        try:
            # Создаем пользователя если его нет
            if user_id:
                await self.create_user(user_id, username, full_name)
            
            # Находим активную смену
            active_shift = await self._fetchone(
                "SELECT id FROM shifts WHERE status = 'active'"
            )
            
            if not active_shift:
                logger.warning(f"Событие {event_type} получено, но нет активной смены")
                return False
            
            shift_id = active_shift[0]
            
            # Обновляем статистику смены
            if event_type == 'event_user_deposit':
                await self._execute(
                    "UPDATE shift_stats SET deposits = deposits + ?, updated_at = ? WHERE shift_id = ?",
                    (amount, datetime.datetime.now().isoformat(), shift_id)
                )
            elif event_type == 'event_new_user':
                await self._execute(
                    "UPDATE shift_stats SET new_users = new_users + 1, updated_at = ? WHERE shift_id = ?",
                    (datetime.datetime.now().isoformat(), shift_id)
                )
            elif event_type == 'event_user_message':
                await self._execute(
                    "UPDATE shift_stats SET messages = messages + 1, updated_at = ? WHERE shift_id = ?",
                    (datetime.datetime.now().isoformat(), shift_id)
                )
            
            # Записываем событие
            await self._execute(
                "INSERT INTO events (shift_id, user_id, type, amount, metadata, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
                (shift_id, user_id, event_type, amount, metadata, datetime.datetime.now().isoformat())
            )
            
            logger.info(f"Событие {event_type} успешно обработано для смены {shift_id}")
            return True
            
        except Exception as e:
            logger.error(f"Ошибка обработки события {event_type}: {e}")
            return False

    async def get_active_shift_info(self) -> Optional[Tuple]:
        """Получение информации об активной смене"""
        return await self._fetchone('''
            SELECT s.type, u.username, s.start_time, ss.deposits, ss.new_users, ss.messages
            FROM shifts s
            LEFT JOIN users u ON s.user_id = u.id
            LEFT JOIN shift_stats ss ON s.id = ss.shift_id
            WHERE s.status = 'active'
            LIMIT 1
        ''')

    async def get_shift_history(self, user_id: int = None, limit: int = 10) -> List[Tuple]:
        """Получение истории смен"""
        if user_id:
            return await self._fetchall('''
                SELECT s.type, s.start_time, s.end_time, ss.deposits, ss.new_users, ss.messages
                FROM shifts s
                LEFT JOIN shift_stats ss ON s.id = ss.shift_id
                WHERE s.user_id = ? AND s.status = 'finished'
                ORDER BY s.end_time DESC
                LIMIT ?
            ''', (user_id, limit))
        else:
            return await self._fetchall('''
                SELECT s.type, u.username, s.start_time, s.end_time, ss.deposits, ss.new_users, ss.messages
                FROM shifts s
                LEFT JOIN users u ON s.user_id = u.id
                LEFT JOIN shift_stats ss ON s.id = ss.shift_id
                WHERE s.status = 'finished'
                ORDER BY s.end_time DESC
                LIMIT ?
            ''', (limit,))

# Глобальный экземпляр базы данных
db = Database()