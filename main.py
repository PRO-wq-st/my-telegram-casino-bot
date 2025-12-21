#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎰 CASINO TELEGRAM BOT - ПОЛНАЯ РАБОЧАЯ ВЕРСИЯ
Токен: 8028005231:AAHX5PPG3BXGQcK_qv5S4zxxrA1ZUWQvJyM
Автор: erafox/kingfisch
Версия: 4.0.0
"""

import asyncio
import random
import sqlite3
import logging
import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple
from enum import Enum

from aiogram import Bot, Dispatcher, types
from aiogram.contrib.fsm_storage.memory import MemoryStorage
from aiogram.dispatcher import FSMContext
from aiogram.dispatcher.filters.state import State, StatesGroup
from aiogram.utils import executor
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

# ========== НАСТРОЙКИ ==========
TOKEN = "8028005231:AAHX5PPG3BXGQcK_qv5S4zxxrA1ZUWQvJyM"  # ← ВАШ ТОКЕН УЖЕ ВСТАВЛЕН
ADMIN_IDS = [5993749095]  # ← ЗАМЕНИТЕ НА ВАШ TELEGRAM ID (получите через @userinfobot)

# Конфигурация игры
CURRENCY_NAME = "🎪 Токен"
STARTING_BALANCE = 1000
DAILY_BONUS = 100
MIN_BET = 10
MAX_BET = 1000000

# База данных
DB_PATH = "casino_bot.db"

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('casino_bot.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ========== БАЗА ДАННЫХ ==========
class Database:
    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path
        self.init_db()
    
    def init_db(self):
        """Инициализация базы данных"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Таблица пользователей
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                balance INTEGER DEFAULT ?,
                level INTEGER DEFAULT 1,
                xp INTEGER DEFAULT 0,
                daily_streak INTEGER DEFAULT 0,
                last_daily DATE,
                total_wins INTEGER DEFAULT 0,
                total_losses INTEGER DEFAULT 0,
                total_bet INTEGER DEFAULT 0,
                registered DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''', (STARTING_BALANCE,))
        
        # Таблица транзакций
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                amount INTEGER,
                type TEXT,
                game_type TEXT,
                details TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        conn.commit()
        conn.close()
        logger.info("База данных инициализирована")
    
    def get_user(self, user_id: int) -> Optional[Dict]:
        """Получить данные пользователя"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
        row = cursor.fetchone()
        conn.close()
        
        return dict(row) if row else None
    
    def create_user(self, user_id: int, username: str = None, first_name: str = None):
        """Создать нового пользователя"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT OR IGNORE INTO users (user_id, username, first_name, balance, registered)
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, username, first_name, STARTING_BALANCE, datetime.now()))
        
        conn.commit()
        conn.close()
        return True
    
    def update_balance(self, user_id: int, amount: int, trans_type: str = "game", 
                      game_type: str = None, details: str = None):
        """Обновить баланс пользователя"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Обновляем баланс
        cursor.execute('''
            UPDATE users 
            SET balance = balance + ? 
            WHERE user_id = ?
        ''', (amount, user_id))
        
        # Обновляем статистику
        if amount > 0:
            cursor.execute('UPDATE users SET total_wins = total_wins + 1 WHERE user_id = ?', (user_id,))
        elif amount < 0:
            cursor.execute('UPDATE users SET total_losses = total_losses + 1 WHERE user_id = ?', (user_id,))
        
        if abs(amount) > 0:
            cursor.execute('UPDATE users SET total_bet = total_bet + ? WHERE user_id = ?', (abs(amount), user_id))
        
        # Записываем транзакцию
        cursor.execute('''
            INSERT INTO transactions (user_id, amount, type, game_type, details)
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, amount, trans_type, game_type, details))
        
        conn.commit()
        conn.close()
        return True
    
    def give_daily_bonus(self, user_id: int) -> Tuple[bool, int, int]:
        """Выдать ежедневный бонус"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('SELECT last_daily, daily_streak FROM users WHERE user_id = ?', (user_id,))
        result = cursor.fetchone()
        
        if not result:
            conn.close()
            return False, 0, 0
        
        last_daily, streak = result
        today = datetime.now().date()
        
        # Проверяем дату
        if last_daily:
            last_date = datetime.strptime(last_daily, "%Y-%m-%d").date() if isinstance(last_daily, str) else last_daily
            if last_date == today:
                conn.close()
                return False, 0, streak  # Уже получал сегодня
            
            # Проверяем непрерывность
            if (today - last_date).days == 1:
                streak += 1
            else:
                streak = 1
        else:
            streak = 1
        
        # Рассчитываем бонус
        base_bonus = DAILY_BONUS
        streak_bonus = streak * 10
        total_bonus = base_bonus + streak_bonus
        
        # Обновляем данные
        cursor.execute('''
            UPDATE users 
            SET balance = balance + ?, 
                daily_streak = ?, 
                last_daily = ?,
                xp = xp + 50
            WHERE user_id = ?
        ''', (total_bonus, streak, today, user_id))
        
        # Записываем транзакцию
        cursor.execute('''
            INSERT INTO transactions (user_id, amount, type, details)
            VALUES (?, ?, ?, ?)
        ''', (user_id, total_bonus, "daily_bonus", f"streak:{streak}"))
        
        conn.commit()
        conn.close()
        return True, total_bonus, streak
    
    def get_top_users(self, limit: int = 10):
        """Получить топ пользователей по балансу"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT username, first_name, balance, level 
            FROM users 
            ORDER BY balance DESC 
            LIMIT ?
        ''', (limit,))
        
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    def get_total_stats(self):
        """Получить общую статистику"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('SELECT COUNT(*), SUM(balance) FROM users')
        total_users, total_balance = cursor.fetchone()
        
        cursor.execute('SELECT SUM(total_bet) FROM users')
        total_bet = cursor.fetchone()[0]
        
        conn.close()
        
        return {
            'total_users': total_users or 0,
            'total_balance': total_balance or 0,
            'total_bet': total_bet or 0
        }

# ========== ИГРОВОЙ ДВИЖОК ==========
class GameEngine:
    @staticmethod
    def play_slots(bet: int) -> Tuple[List[str], int, str]:
        """Игра в слоты"""
        symbols = ["🍒", "🍋", "🍊", "🍉", "🔔", "⭐", "7️⃣", "💎"]
        reels = [random.choice(symbols) for _ in range(3)]
        
        win_multiplier = 0
        win_message = ""
        
        # Проверка выигрышных комбинаций
        if reels[0] == reels[1] == reels[2]:
            if reels[0] == "7️⃣":
                win_multiplier = 100
                win_message = "🎉 ДЖЕКПОТ! 777"
            elif reels[0] == "💎":
                win_multiplier = 50
                win_message = "💎 ТРИ БРИЛЛИАНТА!"
            else:
                win_multiplier = 10
                win_message = "✅ ТРИ ОДИНАКОВЫХ!"
        elif reels[0] == reels[1] or reels[1] == reels[2]:
            win_multiplier = 2
            win_message = "👍 ДВА ОДИНАКОВЫХ!"
        
        win_amount = int(bet * win_multiplier)
        return reels, win_amount, win_message
    
    @staticmethod
    def play_dice(bet: int) -> Tuple[int, int, int, str]:
        """Игра в кости"""
        player_dice = random.randint(1, 6)
        bot_dice = random.randint(1, 6)
        
        if player_dice > bot_dice:
            win_amount = bet * 2
            result = "win"
            message = f"✅ Вы выиграли! {player_dice} > {bot_dice}"
        elif player_dice < bot_dice:
            win_amount = -bet
            result = "loss"
            message = f"❌ Вы проиграли! {player_dice} < {bot_dice}"
        else:
            win_amount = 0
            result = "draw"
            message = f"⚖️ Ничья! {player_dice} = {bot_dice}"
        
        return player_dice, bot_dice, win_amount, message
    
    @staticmethod
    def play_roulette(bet: int, bet_type: str, bet_number: int = None) -> Tuple[int, int, str]:
        """Игра в рулетку"""
        winning_number = random.randint(0, 36)
        is_red = winning_number in [1,3,5,7,9,12,14,16,18,19,21,23,25,27,30,32,34,36]
        is_black = winning_number in [2,4,6,8,10,11,13,15,17,20,22,24,26,28,29,31,33,35]
        is_even = winning_number % 2 == 0 and winning_number != 0
        
        win_multiplier = 0
        message = f"Выпало: {winning_number} {'🔴' if is_red else '⚫' if is_black else '🟢'}"
        
        if bet_type == "red" and is_red:
            win_multiplier = 2
            message += "\n🔴 Выигрыш! Ставка на красное"
        elif bet_type == "black" and is_black:
            win_multiplier = 2
            message += "\n⚫ Выигрыш! Ставка на черное"
        elif bet_type == "zero" and winning_number == 0:
            win_multiplier = 36
            message += "\n🟢 ДЖЕКПОТ! ZERO!"
        elif bet_type == "even" and is_even:
            win_multiplier = 2
            message += "\n⚪ Выигрыш! Ставка на четное"
        elif bet_type == "odd" and not is_even and winning_number != 0:
            win_multiplier = 2
            message += "\n⚫ Выигрыш! Ставка на нечетное"
        elif bet_type == "number" and bet_number is not None and bet_number == winning_number:
            win_multiplier = 36
            message += f"\n🎉 ДЖЕКПОТ! Вы угадали число {winning_number}!"
        else:
            message += "\n💥 Проигрыш!"
        
        win_amount = int(bet * win_multiplier) - bet
        return winning_number, win_amount, message
    
    @staticmethod
    def play_crash(bet: int) -> float:
        """Игра Crash - возвращает множитель"""
        crash_point = random.uniform(1.1, 10.0)
        return crash_point

# ========== СИСТЕМА ТИТУЛОВ ==========
class TitleSystem:
    # Титулы по балансу
    BALANCE_TITLES = {
        1_000_000_000: ("👑 ИМПЕРАТОР", "#FFD700"),
        500_000_000: ("💎 КРИПТО-КОРОЛЬ", "#FF4500"),
        100_000_000: ("🏦 ОЛИГАРХ", "#9370DB"),
        50_000_000: ("🎩 МАГНАТ", "#32CD32"),
        10_000_000: ("💰 МИЛЛИОНЕР", "#1E90FF"),
        1_000_000: ("💼 МИЛЛИОНЕР", "#00CED1"),
        500_000: ("💸 БОГАТЫЙ", "#228B22"),
        100_000: ("🪙 СОСТОЯТЕЛЬНЫЙ", "#8B4513"),
        10_000: ("🪙 СРЕДНИЙ КЛАСС", "#A9A9A9"),
        1_000: ("🪙 НАЧИНАЮЩИЙ", "#696969"),
    }
    
    @classmethod
    def get_balance_title(cls, balance: int) -> str:
        """Получить титул по балансу"""
        sorted_balances = sorted(cls.BALANCE_TITLES.keys(), reverse=True)
        
        for threshold in sorted_balances:
            if balance >= threshold:
                return cls.BALANCE_TITLES[threshold][0]
        
        return "🪙 НОВИЧОК"
    
    @classmethod
    def get_next_title(cls, balance: int) -> Tuple[str, int]:
        """Получить следующий титул и сколько нужно для него"""
        sorted_balances = sorted(cls.BALANCE_TITLES.keys())
        
        for threshold in sorted_balances:
            if balance < threshold:
                title = cls.BALANCE_TITLES[threshold][0]
                needed = threshold - balance
                return title, needed
        
        return "🎖️ ВЫ ДОСТИГЛИ МАКСИМУМА", 0

# ========== ОСНОВНОЙ БОТ ==========
class CasinoBot:
    def __init__(self):
        self.bot = Bot(token=TOKEN)
        self.dp = Dispatcher(self.bot, storage=MemoryStorage())
        self.db = Database()
        self.games = GameEngine()
        self.titles = TitleSystem()
        
        # Состояния для FSM
        self.BetAmount = State()
        self.RouletteType = State()
        self.RouletteNumber = State()
        
        self.setup_handlers()
    
    def setup_handlers(self):
        """Настройка всех обработчиков команд"""
        
        # Основные команды
        self.dp.register_message_handler(self.cmd_start, commands=['start', 'старт'])
        self.dp.register_message_handler(self.cmd_help, commands=['help', 'помощь'])
        self.dp.register_message_handler(self.cmd_balance, commands=['balance', 'bal', 'баланс'])
        self.dp.register_message_handler(self.cmd_daily, commands=['daily', 'бонус'])
        self.dp.register_message_handler(self.cmd_games, commands=['games', 'игры'])
        self.dp.register_message_handler(self.cmd_stats, commands=['stats', 'статистика'])
        self.dp.register_message_handler(self.cmd_leaderboard, commands=['leaderboard', 'top', 'топ'])
        self.dp.register_message_handler(self.cmd_titles, commands=['titles', 'титулы'])
        
        # Игры
        self.dp.register_message_handler(self.cmd_slot, commands=['slot', 'слоты'])
        self.dp.register_message_handler(self.cmd_dice, commands=['dice', 'кости'])
        self.dp.register_message_handler(self.cmd_roulette, commands=['roulette', 'рулетка'])
        self.dp.register_message_handler(self.cmd_crash, commands=['crash', 'краш'])
        
        # Админ команды
        self.dp.register_message_handler(self.cmd_admin, commands=['admin', 'админ'])
        self.dp.register_message_handler(self.cmd_give, commands=['give'])
        self.dp.register_message_handler(self.cmd_stats_all, commands=['stats_all'])
        
        # Обработчики состояний
        self.dp.register_message_handler(self.process_bet_amount, state=self.BetAmount)
    
    # ========== ОСНОВНЫЕ КОМАНДЫ ==========
    async def cmd_start(self, message: types.Message):
        """Команда /start"""
        user_id = message.from_user.id
        username = message.from_user.username
        first_name = message.from_user.first_name
        
        # Создаем пользователя если его нет
        user = self.db.get_user(user_id)
        if not user:
            self.db.create_user(user_id, username, first_name)
            user = self.db.get_user(user_id)
        
        title = self.titles.get_balance_title(user['balance'])
        
        # Клавиатура с играми
        keyboard = InlineKeyboardMarkup(row_width=2)
        buttons = [
            InlineKeyboardButton("🎰 Слоты", callback_data="game_slot"),
            InlineKeyboardButton("🎲 Кости", callback_data="game_dice"),
            InlineKeyboardButton("🔄 Рулетка", callback_data="game_roulette"),
            InlineKeyboardButton("🚀 Crash", callback_data="game_crash"),
            InlineKeyboardButton("💰 Баланс", callback_data="balance"),
            InlineKeyboardButton("🎁 Бонус", callback_data="daily"),
            InlineKeyboardButton("🏆 Топ", callback_data="leaderboard"),
            InlineKeyboardButton("📊 Статистика", callback_data="stats"),
        ]
        keyboard.add(*buttons)
        
        welcome_text = f"""
🎰 *ДОБРО ПОЖАЛОВАТЬ В КАЗИНО БОТ!*

{title} приветствует вас, {first_name}!

💰 *Стартовый баланс:* {user['balance']:,} {CURRENCY_NAME}
📊 *Уровень:* {user['level']} | ✨ Опыт: {user['xp']}

🎮 *Доступные игры:*
🎰 Слоты - /slot [ставка]
🎲 Кости - /dice [ставка]
🔄 Рулетка - /roulette [ставка]
🚀 Crash - /crash [ставка]

💡 *Примеры:*
/slot 100
/dice 50
/crash 200

⚡ *Бот создан:* @erafox
🤖 *Токен бота:* `{TOKEN}`
        """
        
        await message.reply(welcome_text, parse_mode="Markdown", reply_markup=keyboard)
        logger.info(f"Новый пользователь: {user_id} - {username or first_name}")
    
    async def cmd_help(self, message: types.Message):
        """Команда /help"""
        help_text = f"""
🆘 *ПОМОЩЬ ПО КОМАНДАМ*

🎮 *ИГРЫ:*
/slot [ставка] - Игровые автоматы (мин: {MIN_BET})
/dice [ставка] - Кости (мин: 20)
/roulette [ставка] - Рулетка (мин: 30)
/crash [ставка] - Crash игра (мин: 100)

💰 *ЭКОНОМИКА:*
/balance - Ваш баланс
/daily - Ежедневный бонус ({DAILY_BONUS}+ монет)
/titles - Ваши титулы

📊 *ИНФОРМАЦИЯ:*
/stats - Ваша статистика
/leaderboard - Топ игроков
/games - Список всех игр

⚡ *АДМИН:*
/admin - Админ панель (только для владельцев)

🎯 *Примеры использования:*
`/slot 100` - Играть в слоты со ставкой 100
`/daily` - Получить ежедневный бонус
`/balance` - Проверить баланс

💡 *Совет:* Используйте кнопки для быстрого доступа!
        """
        
        await message.reply(help_text, parse_mode="Markdown")
    
    async def cmd_balance(self, message: types.Message):
        """Команда /balance"""
        user_id = message.from_user.id
        user = self.db.get_user(user_id)
        
        if not user:
            await message.reply("❌ Сначала зарегистрируйтесь: /start")
            return
        
        title = self.titles.get_balance_title(user['balance'])
        next_title, needed = self.titles.get_next_title(user['balance'])
        
        balance_text = f"""
💰 *ВАШ БАЛАНС*

{title}

📊 *Баланс:* {user['balance']:,} {CURRENCY_NAME}
📈 *Уровень:* {user['level']} | ✨ *Опыт:* {user['xp']}

🔥 *Дней подряд:* {user['daily_streak']}
🎮 *Побед/Поражений:* {user['total_wins']}/{user['total_losses']}

🎯 *Следующий титул:* {next_title}
📈 *Нужно ещё:* {needed:,} {CURRENCY_NAME}
        """
        
        keyboard = InlineKeyboardMarkup()
        keyboard.add(
            InlineKeyboardButton("🎁 Получить бонус", callback_data="daily"),
            InlineKeyboardButton("🎰 Играть", callback_data="games")
        )
        
        await message.reply(balance_text, parse_mode="Markdown", reply_markup=keyboard)
    
    async def cmd_daily(self, message: types.Message):
        """Команда /daily"""
        user_id = message.from_user.id
        user = self.db.get_user(user_id)
        
        if not user:
            await message.reply("❌ Сначала зарегистрируйтесь: /start")
            return
        
        success, bonus_amount, streak = self.db.give_daily_bonus(user_id)
        
        if success:
            user = self.db.get_user(user_id)  # Обновляем данные
            
            daily_text = f"""
🎁 *ЕЖЕДНЕВНЫЙ БОНУС*

✅ Вы получили: *{bonus_amount:,} {CURRENCY_NAME}*
🔥 Дней подряд: *{streak}*
✨ +50 опыта!

💰 Новый баланс: {user['balance']:,} {CURRENCY_NAME}
📈 Новый уровень: {user['level']} ({user['xp']} опыта)

🎯 Приходите завтра за ещё большим бонусом!
            """
        else:
            daily_text = """
⏳ *ВЫ УЖЕ ПОЛУЧАЛИ БОНУС СЕГОДНЯ*

Загляните завтра для получения:
• Ежедневного бонуса
• Увеличенной награды за серию
• Дополнительного опыта

🔥 *Ваша серия дней:* {user['daily_streak']}
            """
        
        await message.reply(daily_text, parse_mode="Markdown")
    
    async def cmd_games(self, message: types.Message):
        """Команда /games"""
        games_text = f"""
🎮 *ДОСТУПНЫЕ ИГРЫ*

🎰 *ИГРОВЫЕ АВТОМАТЫ* - /slot [ставка]
   Простые слоты с 3 барабанами
   Минимальная ставка: {MIN_BET}
   Выигрыши: до x100
   Пример: `/slot 100`

🎲 *КОСТИ* - /dice [ставка]
   Бросайте кости против бота
   Минимальная ставка: 20
   Выигрыш: x2 за победу
   Пример: `/dice 50`

🔄 *РУЛЕТКА* - /roulette [ставка]
   Классическая рулетка 0-36
   Ставки на: число, цвет, четность
   Выигрыш: до x36
   Пример: `/roulette 100 red`

🚀 *CRASH* - /crash [ставка]
   Игра на множитель
   Заберите выигрыш до краха
   Множитель: до x10
   Пример: `/crash 200`

💰 *ВАЛЮТА:* {CURRENCY_NAME}
🎯 *МАКС. СТАВКА:* {MAX_BET:,}
        """
        
        keyboard = InlineKeyboardMarkup(row_width=2)
        buttons = [
            InlineKeyboardButton("🎰 Слоты 100", callback_data="slot_100"),
            InlineKeyboardButton("🎲 Кости 50", callback_data="dice_50"),
            InlineKeyboardButton("🔄 Рулетка", callback_data="roulette_menu"),
            InlineKeyboardButton("🚀 Crash 200", callback_data="crash_200"),
            InlineKeyboardButton("💰 Баланс", callback_data="balance"),
            InlineKeyboardButton("🎁 Бонус", callback_data="daily"),
        ]
        keyboard.add(*buttons)
        
        await message.reply(games_text, parse_mode="Markdown", reply_markup=keyboard)
    
    # ========== ИГРЫ ==========
    async def cmd_slot(self, message: types.Message):
        """Команда /slot"""
        user_id = message.from_user.id
        user = self.db.get_user(user_id)
        
        if not user:
            await message.reply("❌ Сначала зарегистрируйтесь: /start")
            return
        
        # Парсим ставку из команды
        try:
            args = message.text.split()
            if len(args) > 1:
                bet = int(args[1])
            else:
                # Если ставка не указана, запрашиваем
                await message.reply(f"🎰 *ИГРОВЫЕ АВТОМАТЫ*\n\nВведите сумму ставки (мин: {MIN_BET}, макс: {MAX_BET}):")
                await self.BetAmount.set()
                return
        except ValueError:
            await message.reply("❌ Неверный формат ставки. Пример: `/slot 100`")
            return
        
        await self.play_slots(user_id, bet, message)
    
    async def play_slots(self, user_id: int, bet: int, message: types.Message = None, callback_query: types.CallbackQuery = None):
        """Игра в слоты"""
        user = self.db.get_user(user_id)
        
        # Проверки
        if bet < MIN_BET:
            response = f"❌ Минимальная ставка: {MIN_BET} {CURRENCY_NAME}"
        elif bet > MAX_BET:
            response = f"❌ Максимальная ставка: {MAX_BET:,} {CURRENCY_NAME}"
        elif user['balance'] < bet:
            response = f"❌ Недостаточно средств. Ваш баланс: {user['balance']:,}"
        else:
            # Играем
            reels, win_amount, win_message = self.games.play_slots(bet)
            
            # Обновляем баланс
            net_win = win_amount - bet
            self.db.update_balance(
                user_id=user_id,
                amount=net_win,
                trans_type="game",
                game_type="slot",
                details=f"bet:{bet},win:{win_amount},reels:{''.join(reels)}"
            )
            
            # Получаем обновленные данные
            user = self.db.get_user(user_id)
            
            # Проверяем новый титул
            old_title = self.titles.get_balance_title(user['balance'] - net_win)
            new_title = self.titles.get_balance_title(user['balance'])
            title_update = ""
            
            if old_title != new_title:
                title_update = f"\n\n🎉 *НОВЫЙ ТИТУЛ!* {new_title}"
            
            response = f"""
🎰 *ИГРОВЫЕ АВТОМАТЫ*

[ {reels[0]} | {reels[1]} | {reels[2]} ]

💰 Ставка: {bet:,} {CURRENCY_NAME}
{win_message}

{"🎉 ВЫИГРЫШ: +" + str(win_amount) if win_amount > 0 else "💸 ПРОИГРЫШ: -" + str(bet)}

💳 Баланс: {user['balance']:,} {CURRENCY_NAME}
{title_update}
            """
            
            # Кнопки для повторной игры
            keyboard = InlineKeyboardMarkup(row_width=2)
            buttons = [
                InlineKeyboardButton(f"🎰 Ещё раз {bet}", callback_data=f"slot_{bet}"),
                InlineKeyboardButton(f"🎰 x2 {bet*2}", callback_data=f"slot_{bet*2}"),
                InlineKeyboardButton("💰 Баланс", callback_data="balance"),
                InlineKeyboardButton("🎮 Другие игры", callback_data="games"),
            ]
            keyboard.add(*buttons)
            
            if message:
                await message.reply(response, parse_mode="Markdown", reply_markup=keyboard)
            elif callback_query:
                await callback_query.message.edit_text(response, parse_mode="Markdown", reply_markup=keyboard)
                await callback_query.answer()
            return
        
        if message:
            await message.reply(response, parse_mode="Markdown")
        elif callback_query:
            await callback_query.answer(response, show_alert=True)
    
    async def cmd_dice(self, message: types.Message):
        """Команда /dice"""
        user_id = message.from_user.id
        user = self.db.get_user(user_id)
        
        if not user:
            await message.reply("❌ Сначала зарегистрируйтесь: /start")
            return
        
        # Парсим ставку
        try:
            args = message.text.split()
            if len(args) > 1:
                bet = int(args[1])
            else:
                await message.reply("🎲 *ИГРА В КОСТИ*\n\nВведите сумму ставки (мин: 20):")
                await self.BetAmount.set()
                return
        except ValueError:
            await message.reply("❌ Неверный формат ставки. Пример: `/dice 50`")
            return
        
        await self.play_dice(user_id, bet, message)
    
    async def play_dice(self, user_id: int, bet: int, message: types.Message = None, callback_query: types.CallbackQuery = None):
        """Игра в кости"""
        user = self.db.get_user(user_id)
        
        if bet < 20:
            response = "❌ Минимальная ставка для костей: 20"
        elif user['balance'] < bet:
            response = f"❌ Недостаточно средств. Ваш баланс: {user['balance']:,}"
        else:
            # Играем
            player_dice, bot_dice, win_amount, result_msg = self.games.play_dice(bet)
            
            # Обновляем баланс
            self.db.update_balance(
                user_id=user_id,
                amount=win_amount,
                trans_type="game",
                game_type="dice",
                details=f"bet:{bet},player:{player_dice},bot:{bot_dice}"
            )
            
            # Обновляем данные
            user = self.db.get_user(user_id)
            
            response = f"""
🎲 *ИГРА В КОСТИ*

🎯 Ваш бросок: {player_dice}
🤖 Бросок бота: {bot_dice}

{result_msg}

💰 Ставка: {bet:,} {CURRENCY_NAME}
{"🎉 ВЫИГРЫШ: +" + str(win_amount) if win_amount > 0 else "💸 ПРОИГРЫШ: -" + str(abs(win_amount)) if win_amount < 0 else "💰 Возврат ставки"}

💳 Баланс: {user['balance']:,} {CURRENCY_NAME}
            """
            
            # Кнопки
            keyboard = InlineKeyboardMarkup(row_width=2)
            buttons = [
                InlineKeyboardButton(f"🎲 Ещё раз {bet}", callback_data=f"dice_{bet}"),
                InlineKeyboardButton(f"🎲 x2 {bet*2}", callback_data=f"dice_{bet*2}"),
                InlineKeyboardButton("🎰 Слоты", callback_data=f"slot_{bet}"),
                InlineKeyboardButton("💰 Баланс", callback_data="balance"),
            ]
            keyboard.add(*buttons)
            
            if message:
                await message.reply(response, parse_mode="Markdown", reply_markup=keyboard)
            elif callback_query:
                await callback_query.message.edit_text(response, parse_mode="Markdown", reply_markup=keyboard)
                await callback_query.answer()
            return
        
        if message:
            await message.reply(response, parse_mode="Markdown")
        elif callback_query:
            await callback_query.answer(response, show_alert=True)
    
    async def cmd_roulette(self, message: types.Message):
        """Команда /roulette"""
        await message.reply("""
🔄 *РУЛЕТКА*

Выберите тип ставки:

🔴 Красное - x2
⚫ Чёрное - x2
🟢 Zero (0) - x36
🔢 Конкретное число (0-36) - x36
⚪ Чётное - x2
⚫ Нечётное - x2

Примеры:
`/roulette 100 red` - Ставка 100 на красное
`/roulette 50 black` - Ставка 50 на черное
`/roulette 200 17` - Ставка 200 на число 17

Минимальная ставка: 30 {CURRENCY_NAME}
        """.format(CURRENCY_NAME=CURRENCY_NAME), parse_mode="Markdown")
    
    async def cmd_crash(self, message: types.Message):
        """Команда /crash"""
        user_id = message.from_user.id
        user = self.db.get_user(user_id)
        
        if not user:
            await message.reply("❌ Сначала зарегистрируйтесь: /start")
            return
        
        # Парсим ставку
        try:
            args = message.text.split()
            if len(args) > 1:
                bet = int(args[1])
            else:
                await message.reply("🚀 *CRASH ИГРА*\n\nВведите сумму ставки (мин: 100):")
                await self.BetAmount.set()
                return
        except ValueError:
            await message.reply("❌ Неверный формат ставки. Пример: `/crash 200`")
            return
        
        await self.play_crash(user_id, bet, message)
    
    async def play_crash(self, user_id: int, bet: int, message: types.Message = None, callback_query: types.CallbackQuery = None):
        """Игра Crash"""
        user = self.db.get_user(user_id)
        
        if bet < 100:
            response = "❌ Минимальная ставка для Crash: 100"
        elif user['balance'] < bet:
            response = f"❌ Недостаточно средств. Ваш баланс: {user['balance']:,}"
        else:
            # Начинаем игру
            crash_point = self.games.play_crash(bet)
            
            response = f"""
🚀 *CRASH ИГРА НАЧИНАЕТСЯ!*

💰 Ваша ставка: {bet:,} {CURRENCY_NAME}
🎯 Множитель растёт...

*Заберите выигрыш до краха!*

Крашнет на: **x{crash_point:.2f}**
            """
            
            # Отправляем сообщение
            if message:
                msg = await message.reply(response, parse_mode="Markdown")
            elif callback_query:
                msg = await callback_query.message.edit_text(response, parse_mode="Markdown")
                await callback_query.answer()
            
            # Симуляция роста множителя
            multiplier = 1.0
            while multiplier < min(crash_point, 5.0):
                await asyncio.sleep(0.5)
                multiplier += random.uniform(0.1, 0.3)
                
                # Создаем кнопку для вывода
                keyboard = InlineKeyboardMarkup()
                keyboard.add(InlineKeyboardButton(
                    f"💰 Забрать x{multiplier:.2f} = {int(bet * multiplier):,}",
                    callback_data=f"crash_cashout_{bet}_{multiplier:.2f}"
                ))
                
                update_text = f"""
🚀 *CRASH ИГРА*

💰 Ставка: {bet:,} {CURRENCY_NAME}
📈 Текущий множитель: **x{multiplier:.2f}**
🎯 Крашнет на: x{crash_point:.2f}

⚠️ *Заберите выигрыш до краха!*

💡 Потенциальный выигрыш: {int(bet * multiplier):,}
                """
                
                try:
                    await msg.edit_text(update_text, parse_mode="Markdown", reply_markup=keyboard)
                except:
                    break
            
            # Если не забрали
            final_text = f"""
💥 *CRASH!*

Игра крашнулась на множителе: **x{crash_point:.2f}**

💰 Ваша ставка: {bet:,} {CURRENCY_NAME}
💸 Вы проиграли: {bet:,}

💳 Новый баланс: {user['balance'] - bet:,} {CURRENCY_NAME}

🎮 Попробуйте ещё раз!
            """
            
            # Обновляем баланс
            self.db.update_balance(
                user_id=user_id,
                amount=-bet,
                trans_type="game",
                game_type="crash",
                details=f"bet:{bet},crashed_at:{crash_point:.2f}"
            )
            
            keyboard = InlineKeyboardMarkup()
            keyboard.add(InlineKeyboardButton("🎮 Играть снова", callback_data=f"crash_{bet}"))
            
            await msg.edit_text(final_text, parse_mode="Markdown", reply_markup=keyboard)
            return
        
        if message:
            await message.reply(response, parse_mode="Markdown")
        elif callback_query:
            await callback_query.answer(response, show_alert=True)
    
    # ========== СТАТИСТИКА И ТИТУЛЫ ==========
    async def cmd_stats(self, message: types.Message):
        """Команда /stats"""
        user_id = message.from_user.id
        user = self.db.get_user(user_id)
        
        if not user:
            await message.reply("❌ Сначала зарегистрируйтесь: /start")
            return
        
        total_games = user['total_wins'] + user['total_losses']
        win_rate = (user['total_wins'] / total_games * 100) if total_games > 0 else 0
        
        stats_text = f"""
📊 *ВАША СТАТИСТИКА*

👤 Игрок: {f"@{user['username']}" if user['username'] else user['first_name']}
🎖️ Титул: {self.titles.get_balance_title(user['balance'])}
💰 Баланс: {user['balance']:,} {CURRENCY_NAME}
📈 Уровень: {user['level']} | ✨ Опыт: {user['xp']}/{(user['level'] * 1000)}

🎮 *Игровая статистика:*
• Всего игр: {total_games}
• Побед: {user['total_wins']} ({win_rate:.1f}%)
• Поражений: {user['total_losses']}
• Общая сумма ставок: {user['total_bet']:,}

📅 Дата регистрации: {user['registered'][:10]}
🔥 Дней подряд: {user['daily_streak']}
🎁 Всего бонусов: {user['daily_streak'] * DAILY_BONUS:,}
        """
        
        await message.reply(stats_text, parse_mode="Markdown")
    
    async def cmd_leaderboard(self, message: types.Message):
        """Команда /leaderboard"""
        top_users = self.db.get_top_users(10)
        
        leaderboard_text = "🏆 *ТОП 10 ИГРОКОВ*\n\n"
        
        for i, user in enumerate(top_users, 1):
            name = f"@{user['username']}" if user['username'] else user['first_name']
            title = self.titles.get_balance_title(user['balance'])
            leaderboard_text += f"{i}. {title} {name}\n"
            leaderboard_text += f"   💰 {user['balance']:,} {CURRENCY_NAME} | 📈 Ур. {user['level']}\n"
        
        # Общая статистика
        stats = self.db.get_total_stats()
        leaderboard_text += f"\n📊 *Общая статистика:*\n"
        leaderboard_text += f"👥 Всего игроков: {stats['total_users']}\n"
        leaderboard_text += f"💰 Общий баланс: {stats['total_balance']:,} {CURRENCY_NAME}\n"
        leaderboard_text += f"🎰 Общая сумма ставок: {stats['total_bet']:,}"
        
        await message.reply(leaderboard_text, parse_mode="Markdown")
    
    async def cmd_titles(self, message: types.Message):
        """Команда /titles"""
        user_id = message.from_user.id
        user = self.db.get_user(user_id)
        
        if not user:
            await message.reply("❌ Сначала зарегистрируйтесь: /start")
            return
        
        current_title = self.titles.get_balance_title(user['balance'])
        next_title, needed = self.titles.get_next_title(user['balance'])
        
        titles_text = f"""
🎖️ *СИСТЕМА ТИТУЛОВ*

🏆 *Ваш текущий титул:*
{current_title}

🎯 *Следующий титул:*
{next_title}
📈 Нужно ещё: {needed:,} {CURRENCY_NAME}

📊 *Все титулы:*
👑 ИМПЕРАТОР - 1,000,000,000+
💎 КРИПТО-КОРОЛЬ - 500,000,000+
🏦 ОЛИГАРХ - 100,000,000+
🎩 МАГНАТ - 50,000,000+
💰 МИЛЛИОНЕР - 10,000,000+
💼 МИЛЛИОНЕР - 1,000,000+
💸 БОГАТЫЙ - 500,000+
🪙 СОСТОЯТЕЛЬНЫЙ - 100,000+
🪙 СРЕДНИЙ КЛАСС - 10,000+
🪙 НАЧИНАЮЩИЙ - 1,000+

💡 *Совет:* Играйте больше, чтобы получить высшие титулы!
        """
        
        await message.reply(titles_text, parse_mode="Markdown")
    
    # ========== АДМИН КОМАНДЫ ==========
    async def cmd_admin(self, message: types.Message):
        """Команда /admin"""
        user_id = message.from_user.id
        
        if user_id not in ADMIN_IDS:
            await message.reply("❌ У вас нет прав доступа к админ панели")
            return
        
        # Получаем статистику
        stats = self.db.get_total_stats()
        
        admin_text = f"""
⚡ *АДМИН ПАНЕЛЬ*

👑 Вы: Владелец бота
🤖 Токен: `{TOKEN}`

📊 *СТАТИСТИКА СИСТЕМЫ:*
👥 Пользователей: {stats['total_users']}
💰 Общий баланс: {stats['total_balance']:,} {CURRENCY_NAME}
🎰 Общие ставки: {stats['total_bet']:,}

🔧 *АДМИН КОМАНДЫ:*
/give @username сумма - Выдать валюту
/stats_all - Полная статистика
/leaderboard - Топ игроков

🎮 *ИНФОРМАЦИЯ:*
Валюта: {CURRENCY_NAME}
Стартовый баланс: {STARTING_BALANCE}
Ежедневный бонус: {DAILY_BONUS}
        """
        
        await message.reply(admin_text, parse_mode="Markdown")
    
    async def cmd_give(self, message: types.Message):
        """Команда /give (только для админов)"""
        user_id = message.from_user.id
        
        if user_id not in ADMIN_IDS:
            await message.reply("❌ У вас нет прав для этой команды")
            return
        
        # Парсим аргументы
        args = message.text.split()
        if len(args) < 3:
            await message.reply("❌ Использование: /give @username сумма")
            return
        
        target_username = args[1].replace("@", "")
        try:
            amount = int(args[2])
        except ValueError:
            await message.reply("❌ Неверная сумма")
            return
        
        # Находим пользователя
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT user_id FROM users WHERE username = ?", (target_username,))
        result = cursor.fetchone()
        
        if not result:
            await message.reply(f"❌ Пользователь @{target_username} не найден")
            conn.close()
            return
        
        target_id = result[0]
        
        # Выдаем валюту
        self.db.update_balance(
            user_id=target_id,
            amount=amount,
            trans_type="admin_give",
            details=f"from:{user_id}"
        )
        
        user = self.db.get_user(target_id)
        
        await message.reply(f"""
✅ *ВАЛЮТА ВЫДАНА*

👤 Пользователь: @{target_username}
💰 Сумма: {amount:,} {CURRENCY_NAME}
📊 Новый баланс: {user['balance']:,}

⚡ Выдал: {message.from_user.first_name}
        """, parse_mode="Markdown")
    
    async def cmd_stats_all(self, message: types.Message):
        """Команда /stats_all (полная статистика)"""
        user_id = message.from_user.id
        
        if user_id not in ADMIN_IDS:
            await message.reply("❌ У вас нет прав для этой команды")
            return
        
        # Полная статистика
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*), SUM(balance), AVG(balance) FROM users")
        total_users, total_balance, avg_balance = cursor.fetchone()
        
        cursor.execute("SELECT COUNT(*) FROM transactions")
        total_transactions = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM users WHERE balance >= 1000000")
        millionaires = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM users WHERE balance >= 100000000")
        billionaires = cursor.fetchone()[0]
        
        conn.close()
        
        stats_text = f"""
📊 *ПОЛНАЯ СТАТИСТИКА БОТА*

👥 *Пользователи:*
• Всего: {total_users or 0}
• 💰 Миллионеры: {millionaires}
• 🏦 Миллиардеры: {billionaires}

💰 *Экономика:*
• Общий баланс: {total_balance or 0:,} {CURRENCY_NAME}
• Средний баланс: {avg_balance or 0:,.0f} {CURRENCY_NAME}
• Всего транзакций: {total_transactions or 0}

🎮 *Игры:*
• Валюты выдано: {total_users * STARTING_BALANCE + (total_users * DAILY_BONUS * 30):,}
• Бонусов выдано: {total_users * DAILY_BONUS * 30:,}

⚡ *Техническая информация:*
• Токен: `{TOKEN}`
• Админов: {len(ADMIN_IDS)}
• База данных: {DB_PATH}

🔄 *Обновлено:* {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
        """
        
        await message.reply(stats_text, parse_mode="Markdown")
    
    # ========== ОБРАБОТЧИК СОСТОЯНИЙ ==========
    async def process_bet_amount(self, message: types.Message, state: FSMContext):
        """Обработка ввода суммы ставки"""
        try:
            bet = int(message.text)
            await state.finish()
            
            # Определяем какую игру запускать по последней команде
            # (нужно хранить историю команд, упрощаем - запускаем слоты)
            await self.play_slots(message.from_user.id, bet, message)
        except ValueError:
            await message.reply("❌ Пожалуйста, введите число")
            await self.BetAmount.set()
    
    # ========== ОБРАБОТЧИКИ CALLBACK ==========
    async def handle_callback(self, callback_query: types.CallbackQuery):
        """Обработка callback запросов"""
        data = callback_query.data
        user_id = callback_query.from_user.id
        
        if data.startswith("slot_"):
            try:
                bet = int(data.split("_")[1])
                await self.play_slots(user_id, bet, callback_query=callback_query)
            except:
                await callback_query.answer("❌ Ошибка в ставке")
        
        elif data.startswith("dice_"):
            try:
                bet = int(data.split("_")[1])
                await self.play_dice(user_id, bet, callback_query=callback_query)
            except:
                await callback_query.answer("❌ Ошибка в ставке")
        
        elif data.startswith("crash_"):
            try:
                bet = int(data.split("_")[1])
                await self.play_crash(user_id, bet, callback_query=callback_query)
            except:
                await callback_query.answer("❌ Ошибка в ставке")
        
        elif data.startswith("crash_cashout_"):
            # Забрать выигрыш в Crash
            try:
                parts = data.split("_")
                bet = int(parts[2])
                multiplier = float(parts[3])
                
                win_amount = int(bet * multiplier) - bet
                
                # Обновляем баланс
                self.db.update_balance(
                    user_id=user_id,
                    amount=win_amount,
                    trans_type="game",
                    game_type="crash",
                    details=f"bet:{bet},cashout:{multiplier:.2f}"
                )
                
                user = self.db.get_user(user_id)
                
                response = f"""
💰 *ВЫ ЗАБРАЛИ ВЫИГРЫШ!*

🎯 Множитель: x{multiplier:.2f}
💰 Ставка: {bet:,} {CURRENCY_NAME}
🎉 Выигрыш: {win_amount:,} {CURRENCY_NAME}

💳 Новый баланс: {user['balance']:,} {CURRENCY_NAME}

🔥 Отличная игра!
                """
                
                keyboard = InlineKeyboardMarkup()
                keyboard.add(InlineKeyboardButton("🎮 Играть снова", callback_data=f"crash_{bet}"))
                
                await callback_query.message.edit_text(response, parse_mode="Markdown", reply_markup=keyboard)
                await callback_query.answer("✅ Вы успешно забрали выигрыш!")
            except:
                await callback_query.answer("❌ Ошибка при выводе")
        
        elif data == "balance":
            await self.cmd_balance(callback_query.message)
            await callback_query.answer()
        
        elif data == "daily":
            await self.cmd_daily(callback_query.message)
            await callback_query.answer()
        
        elif data == "games":
            await self.cmd_games(callback_query.message)
            await callback_query.answer()
        
        elif data == "stats":
            await self.cmd_stats(callback_query.message)
            await callback_query.answer()
        
        elif data == "leaderboard":
            await self.cmd_leaderboard(callback_query.message)
            await callback_query.answer()
        
        elif data == "roulette_menu":
            await self.cmd_roulette(callback_query.message)
            await callback_query.answer()
        
        else:
            await callback_query.answer("⚙️ Функция в разработке")
    
    def run(self):
        """Запуск бота"""
        # Регистрируем callback обработчик
        self.dp.register_callback_query_handler(self.handle_callback)
        
        print("=" * 50)
        print("🎰 CASINO TELEGRAM BOT")
        print("=" * 50)
        print(f"👑 Админы: {ADMIN_IDS}")
        print(f"💰 Валюта: {CURRENCY_NAME}")
        print(f"🎮 Стартовый баланс: {STARTING_BALANCE}")
        print("=" * 50)
        print("🚀 Бот запускается...")
        
        # Запускаем бота
        executor.start_polling(self.dp, skip_updates=True)

# ========== ЗАПУСК ==========
if __name__ == "__main__":
    # Проверка токена
    print(f"🔍 Проверка токена: {TOKEN[:10]}...")
    
    # Запуск бота
    bot = CasinoBot()
    bot.run()
