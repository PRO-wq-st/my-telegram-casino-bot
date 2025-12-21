#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🎰 CASINO TELEGRAM BOT - ПОЛНАЯ ВЕРСИЯ
Версия: 3.0.0 | Автор: erafox | Дата: 2025-12-21
Лицензия: MIT

Особенности:
1. Полная система титулов и ролей
2. 5 игр (слоты, кости, рулетка, блэкджек, краш)
3. Админ панель с правами
4. Работа в AyuGram/ExtraGram и standalone
5. Оптимизация для мобильных устройств
"""

# ========== ИМПОРТЫ И КОНФИГУРАЦИЯ ==========
import os
import sys
import json
import random
import sqlite3
import asyncio
import hashlib
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple, Union
from enum import Enum
from dataclasses import dataclass

# Проверка среды выполнения
try:
    # Режим плагина AyuGram/ExtraGram
    from base_plugin import BasePlugin, HookResult, HookStrategy
    from client_utils import run_on_queue, send_message
    PLUGIN_MODE = True
    print("✅ Режим: Плагин AyuGram/ExtraGram")
except ImportError:
    # Standalone режим с aiogram
    PLUGIN_MODE = False
    try:
        from aiogram import Bot, Dispatcher, types
        from aiogram.contrib.fsm_storage.memory import MemoryStorage
        from aiogram.dispatcher import FSMContext
        from aiogram.dispatcher.filters.state import State, StatesGroup
        from aiogram.utils import executor
        print("✅ Режим: Standalone с aiogram")
    except ImportError:
        print("❌ Установите aiogram: pip install aiogram")
        sys.exit(1)

# ========== КОНСТАНТЫ И КОНФИГУРАЦИЯ ==========
class Config:
    # Основные настройки (изменяйте здесь!)
    BOT_TOKEN = os.getenv("BOT_TOKEN", "ВАШ_ТОКЕН_ЗДЕСЬ")
    ADMIN_IDS = [int(x.strip()) for x in os.getenv("ADMIN_IDS", "123456789").split(",")]
    ADMIN_USER_IDS = []  # Дополнительные админы
    MODERATOR_IDS = []   # Модераторы
    HELPER_IDS = []      # Помощники
    VIP_IDS = []         # VIP игроки
    
    # Экономика
    CURRENCY_NAME = "🎪 Токен"
    STARTING_BALANCE = 1000
    DAILY_BONUS = 100
    MIN_BET = 10
    MAX_BET = 1000000
    
    # Пути
    DB_PATH = "casino_bot.db"
    BACKUP_DIR = "backups"
    
    # Игровые настройки
    HOUSE_EDGE = 0.05  # 5% комиссия казино
    SLOT_SYMBOLS = ["🍒", "🍋", "🍊", "🍉", "🔔", "⭐", "7️⃣", "💎"]
    
    # Система титулов
    BALANCE_TITLES = {
        1_000_000_000: ("👑 ИМПЕРАТОР", "#FFD700", "Баланс: 1B+"),
        500_000_000: ("💎 КРИПТО-КОРОЛЬ", "#FF4500", "Баланс: 500M+"),
        100_000_000: ("🏦 ОЛИГАРХ", "#9370DB", "Баланс: 100M+"),
        50_000_000: ("🎩 МАГНАТ", "#32CD32", "Баланс: 50M+"),
        10_000_000: ("💰 МИЛЛИОНЕР", "#1E90FF", "Баланс: 10M+"),
        5_000_000: ("💵 МУЛЬТИМИЛЛИОНЕР", "#FF69B4", "Баланс: 5M+"),
        1_000_000: ("💼 МИЛЛИОНЕР", "#00CED1", "Баланс: 1M+"),
        500_000: ("💸 БОГАТЫЙ", "#228B22", "Баланс: 500K+"),
        100_000: ("🪙 СОСТОЯТЕЛЬНЫЙ", "#8B4513", "Баланс: 100K+"),
        10_000: ("🪙 СРЕДНИЙ КЛАСС", "#A9A9A9", "Баланс: 10K+"),
        1_000: ("🪙 НАЧИНАЮЩИЙ", "#696969", "Баланс: 1K+"),
    }
    
    ADMIN_ROLES = {
        "owner": {
            "title": "👑 СОЗДАТЕЛЬ",
            "color": "#FF0000",
            "description": "Владелец бота",
            "permissions": ["all"],
            "icon": "👑"
        },
        "admin": {
            "title": "⚡ АДМИНИСТРАТОР",
            "color": "#FF8C00",
            "description": "Администратор",
            "permissions": ["give_money", "ban_users", "reset_stats", "view_logs"],
            "icon": "⚡"
        },
        "moderator": {
            "title": "🛡️ МОДЕРАТОР",
            "color": "#4169E1",
            "description": "Модератор чата",
            "permissions": ["warn_users", "view_reports", "mute_chat"],
            "icon": "🛡️"
        },
        "helper": {
            "title": "🤝 ПОМОЩНИК",
            "color": "#32CD32",
            "description": "Помощник админа",
            "permissions": ["view_stats", "answer_questions"],
            "icon": "🤝"
        },
        "vip": {
            "title": "⭐ VIP",
            "color": "#FFD700",
            "description": "VIP игрок",
            "permissions": ["vip_bonus", "priority_support"],
            "icon": "⭐"
        },
    }

# ========== БАЗА ДАННЫХ ==========
class Database:
    def __init__(self, db_path=Config.DB_PATH):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        """Инициализация всех таблиц"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Пользователи
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                last_name TEXT,
                balance INTEGER DEFAULT ?,
                level INTEGER DEFAULT 1,
                xp INTEGER DEFAULT 0,
                daily_streak INTEGER DEFAULT 0,
                last_daily DATE,
                total_wins INTEGER DEFAULT 0,
                total_losses INTEGER DEFAULT 0,
                total_bet INTEGER DEFAULT 0,
                registered DATETIME DEFAULT CURRENT_TIMESTAMP,
                last_active DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''', (Config.STARTING_BALANCE,))
        
        # Транзакции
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
        
        # Админ роли
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS admin_roles (
                user_id INTEGER PRIMARY KEY,
                role TEXT DEFAULT 'user',
                assigned_by INTEGER,
                assigned_date DATE DEFAULT CURRENT_DATE,
                permissions TEXT DEFAULT '',
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        # Титулы пользователей
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS user_titles (
                user_id INTEGER,
                title_id TEXT,
                title_type TEXT,
                acquired_date DATE DEFAULT CURRENT_DATE,
                is_active INTEGER DEFAULT 1,
                PRIMARY KEY (user_id, title_id),
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        # Активные титулы
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS active_titles (
                user_id INTEGER PRIMARY KEY,
                balance_title TEXT,
                admin_title TEXT,
                achievement_title TEXT,
                display_title TEXT,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        # Инвентарь
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                item_id TEXT,
                item_name TEXT,
                quantity INTEGER DEFAULT 1,
                acquired_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                expires_date DATETIME,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        conn.commit()
        conn.close()
        
        # Добавляем владельцев
        self._add_default_admins()
    
    def _add_default_admins(self):
        """Добавление администраторов по умолчанию"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        for owner_id in Config.ADMIN_IDS:
            cursor.execute('''
                INSERT OR REPLACE INTO admin_roles (user_id, role, permissions)
                VALUES (?, ?, ?)
            ''', (owner_id, "owner", "all"))
        
        for admin_id in Config.ADMIN_USER_IDS:
            cursor.execute('''
                INSERT OR REPLACE INTO admin_roles (user_id, role, permissions)
                VALUES (?, ?, ?)
            ''', (admin_id, "admin", ",".join(Config.ADMIN_ROLES["admin"]["permissions"])))
        
        for mod_id in Config.MODERATOR_IDS:
            cursor.execute('''
                INSERT OR REPLACE INTO admin_roles (user_id, role, permissions)
                VALUES (?, ?, ?)
            ''', (mod_id, "moderator", ",".join(Config.ADMIN_ROLES["moderator"]["permissions"])))
        
        for helper_id in Config.HELPER_IDS:
            cursor.execute('''
                INSERT OR REPLACE INTO admin_roles (user_id, role, permissions)
                VALUES (?, ?, ?)
            ''', (helper_id, "helper", ",".join(Config.ADMIN_ROLES["helper"]["permissions"])))
        
        for vip_id in Config.VIP_IDS:
            cursor.execute('''
                INSERT OR REPLACE INTO admin_roles (user_id, role, permissions)
                VALUES (?, ?, ?)
            ''', (vip_id, "vip", ",".join(Config.ADMIN_ROLES["vip"]["permissions"])))
        
        conn.commit()
        conn.close()
    
    def get_connection(self):
        """Получить соединение с БД"""
        return sqlite3.connect(self.db_path)
    
    def get_user(self, user_id: int) -> Optional[Dict]:
        """Получить данные пользователя"""
        conn = self.get_connection()
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT u.*, ar.role as admin_role
            FROM users u
            LEFT JOIN admin_roles ar ON u.user_id = ar.user_id
            WHERE u.user_id = ?
        ''', (user_id,))
        
        row = cursor.fetchone()
        conn.close()
        
        return dict(row) if row else None
    
    def create_user(self, user_id: int, username: str = None, first_name: str = None, last_name: str = None):
        """Создать нового пользователя"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT OR IGNORE INTO users (user_id, username, first_name, last_name, balance, registered)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (user_id, username, first_name, last_name, Config.STARTING_BALANCE, datetime.now()))
        
        conn.commit()
        conn.close()
        return True
    
    def update_balance(self, user_id: int, amount: int, transaction_type: str = "game", game_type: str = None, details: str = None):
        """Обновить баланс пользователя"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Обновляем баланс
        cursor.execute('''
            UPDATE users 
            SET balance = balance + ?, last_active = ?
            WHERE user_id = ?
        ''', (amount, datetime.now(), user_id))
        
        # Записываем транзакцию
        cursor.execute('''
            INSERT INTO transactions (user_id, amount, type, game_type, details)
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, amount, transaction_type, game_type, details))
        
        # Обновляем статистику
        if amount > 0:
            cursor.execute('''
                UPDATE users SET total_wins = total_wins + 1 
                WHERE user_id = ?
            ''', (user_id,))
        elif amount < 0:
            cursor.execute('''
                UPDATE users SET total_losses = total_losses + 1 
                WHERE user_id = ?
            ''', (user_id,))
        
        if abs(amount) > 0:
            cursor.execute('''
                UPDATE users SET total_bet = total_bet + ? 
                WHERE user_id = ?
            ''', (abs(amount), user_id))
        
        conn.commit()
        conn.close()
        return True
    
    def give_daily_bonus(self, user_id: int) -> Tuple[bool, int]:
        """Выдать ежедневный бонус"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Получаем данные пользователя
        cursor.execute('SELECT last_daily, daily_streak FROM users WHERE user_id = ?', (user_id,))
        result = cursor.fetchone()
        
        if not result:
            conn.close()
            return False, 0
        
        last_daily, streak = result
        today = datetime.now().date()
        
        # Проверяем дату
        if last_daily:
            last_date = datetime.strptime(last_daily, "%Y-%m-%d").date() if isinstance(last_daily, str) else last_daily
            if last_date == today:
                conn.close()
                return False, 0  # Уже получал сегодня
            
            # Проверяем непрерывность
            if (today - last_date).days == 1:
                streak += 1
            else:
                streak = 1
        else:
            streak = 1
        
        # Рассчитываем бонус
        base_bonus = Config.DAILY_BONUS
        streak_bonus = streak * 10
        total_bonus = base_bonus + streak_bonus
        
        # Обновляем данные
        cursor.execute('''
            UPDATE users 
            SET balance = balance + ?, 
                daily_streak = ?, 
                last_daily = ?,
                xp = xp + 50,
                last_active = ?
            WHERE user_id = ?
        ''', (total_bonus, streak, today, datetime.now(), user_id))
        
        # Записываем транзакцию
        cursor.execute('''
            INSERT INTO transactions (user_id, amount, type, details)
            VALUES (?, ?, ?, ?)
        ''', (user_id, total_bonus, "daily_bonus", f"streak:{streak}"))
        
        conn.commit()
        conn.close()
        return True, total_bonus

# ========== СИСТЕМА ТИТУЛОВ ==========
class TitleSystem:
    def __init__(self, db: Database):
        self.db = db
    
    def get_balance_title(self, balance: int) -> Dict:
        """Получить титул по балансу"""
        sorted_balances = sorted(Config.BALANCE_TITLES.keys(), reverse=True)
        
        for threshold in sorted_balances:
            if balance >= threshold:
                title, color, description = Config.BALANCE_TITLES[threshold]
                return {
                    "id": f"balance_{threshold}",
                    "title": title,
                    "color": color,
                    "description": description,
                    "threshold": threshold,
                    "icon": title.split()[0]
                }
        
        return {
            "id": "balance_0",
            "title": "🪙 НОВИЧОК",
            "color": "#A9A9A9",
            "description": "Баланс: менее 1K токенов",
            "threshold": 0,
            "icon": "🪙"
        }
    
    def get_user_role(self, user_id: int) -> Dict:
        """Получить роль пользователя"""
        conn = self.db.get_connection()
        cursor = conn.cursor()
        
        cursor.execute("SELECT role, permissions FROM admin_roles WHERE user_id = ?", (user_id,))
        result = cursor.fetchone()
        conn.close()
        
        if result:
            role, permissions = result
            if role in Config.ADMIN_ROLES:
                role_info = Config.ADMIN_ROLES[role]
                return {
                    "role": role,
                    "title": role_info["title"],
                    "color": role_info["color"],
                    "description": role_info["description"],
                    "permissions": permissions.split(",") if permissions else [],
                    "icon": role_info["icon"]
                }
        
        return {
            "role": "user",
            "title": "👤 ИГРОК",
            "color": "#808080",
            "description": "Обычный игрок",
            "permissions": [],
            "icon": "👤"
        }
    
    def get_user_full_title(self, user_id: int) -> str:
        """Получить полный титул пользователя"""
        user = self.db.get_user(user_id)
        if not user:
            return "🪙 НОВИЧОК"
        
        role_info = self.get_user_role(user_id)
        balance_title = self.get_balance_title(user["balance"])
        
        # Приоритет: админ роль > титул по балансу
        if role_info["role"] != "user":
            return role_info["title"]
        
        return balance_title["title"]
    
    def update_user_titles(self, user_id: int):
        """Обновить все титулы пользователя"""
        user = self.db.get_user(user_id)
        if not user:
            return
        
        balance = user["balance"]
        role_info = self.get_user_role(user_id)
        
        # Титул по балансу
        balance_title = self.get_balance_title(balance)
        
        # Проверяем достижения
        achievements = []
        
        # Миллиардер
        if balance >= 1_000_000_000:
            achievements.append("billionaire")
        
        # Миллионер
        if balance >= 1_000_000:
            achievements.append("millionaire")
        
        # Сохраняем активные титулы
        conn = self.db.get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT OR REPLACE INTO active_titles 
            (user_id, balance_title, admin_title, achievement_title, display_title)
            VALUES (?, ?, ?, ?, ?)
        ''', (
            user_id,
            balance_title["title"],
            role_info["title"],
            ",".join(achievements) if achievements else "",
            role_info["title"] if role_info["role"] != "user" else balance_title["title"]
        ))
        
        conn.commit()
        conn.close()

# ========== ИГРОВОЙ ДВИЖОК ==========
class GameEngine:
    @staticmethod
    def play_slots(bet: int) -> Tuple[List[str], int, str]:
        """Игра в слоты"""
        symbols = Config.SLOT_SYMBOLS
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
    def play_crash(bet: int) -> Tuple[float, int]:
        """Игра Crash"""
        crash_point = random.uniform(1.1, 10.0)
        return crash_point, bet

# ========== ОСНОВНОЙ КЛАСС БОТА ==========
class CasinoBot:
    def __init__(self):
        self.db = Database()
        self.titles = TitleSystem(self.db)
        self.games = GameEngine()
        
        if not PLUGIN_MODE:
            self.bot = Bot(token=Config.BOT_TOKEN)
            self.dp = Dispatcher(self.bot, storage=MemoryStorage())
            self.setup_handlers()
    
    def setup_handlers(self):
        """Настройка обработчиков команд (для standalone режима)"""
        from aiogram import types
        
        @self.dp.message_handler(commands=['start'])
        async def cmd_start(message: types.Message):
            await self.handle_start(message)
        
        @self.dp.message_handler(commands=['balance', 'bal'])
        async def cmd_balance(message: types.Message):
            await self.handle_balance(message)
        
        @self.dp.message_handler(commands=['daily'])
        async def cmd_daily(message: types.Message):
            await self.handle_daily(message)
        
        @self.dp.message_handler(commands=['games'])
        async def cmd_games(message: types.Message):
            await self.handle_games(message)
        
        @self.dp.message_handler(commands=['slot'])
        async def cmd_slot(message: types.Message):
            await self.handle_slot(message)
        
        @self.dp.message_handler(commands=['dice'])
        async def cmd_dice(message: types.Message):
            await self.handle_dice(message)
        
        @self.dp.message_handler(commands=['titles'])
        async def cmd_titles(message: types.Message):
            await self.handle_titles(message)
        
        @self.dp.message_handler(commands=['leaderboard', 'top'])
        async def cmd_leaderboard(message: types.Message):
            await self.handle_leaderboard(message)
        
        @self.dp.message_handler(commands=['stats'])
        async def cmd_stats(message: types.Message):
            await self.handle_stats(message)
        
        @self.dp.message_handler(commands=['admin'])
        async def cmd_admin(message: types.Message):
            await self.handle_admin(message)
    
    # ========== ОБРАБОТЧИКИ КОМАНД ==========
    async def handle_start(self, message_or_params):
        """Обработка команды /start"""
        if PLUGIN_MODE:
            user_id = message_or_params.peer
            params = message_or_params
            is_plugin = True
        else:
            user_id = message_or_params.from_user.id
            message = message_or_params
            is_plugin = False
        
        # Создаем/получаем пользователя
        user_data = None
        if not is_plugin:
            user_data = self.db.get_user(user_id)
            if not user_data:
                self.db.create_user(
                    user_id=user_id,
                    username=message.from_user.username,
                    first_name=message.from_user.first_name,
                    last_name=message.from_user.last_name
                )
                user_data = self.db.get_user(user_id)
        
        # Получаем баланс
        balance = user_data["balance"] if user_data else Config.STARTING_BALANCE
        title = self.titles.get_user_full_title(user_id)
        
        response = f"""
🎰 *ВИРТУАЛЬНОЕ КАЗИНО*

{title} приветствует вас!

💰 Стартовый баланс: {balance:,} {Config.CURRENCY_NAME}

📋 *Основные команды:*
/balance - Проверить баланс
/daily - Ежедневный бонус
/games - Список всех игр
/titles - Система титулов
/stats - Ваша статистика
/leaderboard - Таблица лидеров

🎮 *Игры:*
/slot [ставка] - Игровые автоматы
/dice [ставка] - Кости
/roulette [ставка] - Рулетка (скоро)
/crash [ставка] - Crash (скоро)

💡 *Пример:* /slot 100
        """
        
        if is_plugin:
            send_message({"peer": params.peer, "message": response})
        else:
            await message.reply(response, parse_mode="Markdown")
    
    async def handle_balance(self, message_or_params):
        """Обработка команды /balance"""
        if PLUGIN_MODE:
            user_id = message_or_params.peer
            params = message_or_params
            is_plugin = True
        else:
            user_id = message_or_params.from_user.id
            message = message_or_params
            is_plugin = False
        
        user_data = self.db.get_user(user_id)
        if not user_data:
            response = "❌ Вы не зарегистрированы. Используйте /start"
        else:
            balance = user_data["balance"]
            title = self.titles.get_user_full_title(user_id)
            
            response = f"""
💰 *ВАШ БАЛАНС*

{title}

📊 Баланс: *{balance:,} {Config.CURRENCY_NAME}*
📈 Уровень: {user_data['level']}
✨ Опыт: {user_data['xp']}/{(user_data['level'] * 1000)}

🔥 Дней подряд: {user_data['daily_streak']}
🎮 Побед/Поражений: {user_data['total_wins']}/{user_data['total_losses']}
            """
        
        if is_plugin:
            send_message({"peer": params.peer, "message": response})
        else:
            await message.reply(response, parse_mode="Markdown")
    
    async def handle_daily(self, message_or_params):
        """Обработка команды /daily"""
        if PLUGIN_MODE:
            user_id = message_or_params.peer
            params = message_or_params
            is_plugin = True
        else:
            user_id = message_or_params.from_user.id
            message = message_or_params
            is_plugin = False
        
        success, bonus_amount = self.db.give_daily_bonus(user_id)
        
        if success:
            user_data = self.db.get_user(user_id)
            streak = user_data["daily_streak"]
            
            response = f"""
🎁 *ЕЖЕДНЕВНЫЙ БОНУС*

✅ Вы получили: *{bonus_amount:,} {Config.CURRENCY_NAME}*
🔥 Дней подряд: *{streak}*
✨ +50 опыта!

💰 Новый баланс: {user_data['balance']:,} {Config.CURRENCY_NAME}
            """
        else:
            response = "⏳ Вы уже получали бонус сегодня. Приходите завтра!"
        
        if is_plugin:
            send_message({"peer": params.peer, "message": response})
        else:
            await message.reply(response, parse_mode="Markdown")
    
    async def handle_games(self, message_or_params):
        """Обработка команды /games"""
        response = """
🎮 *ДОСТУПНЫЕ ИГРЫ*

🎰 *Игровые автоматы* - /slot [ставка]
   Простые слоты с 3 барабанами
   Минимальная ставка: 10
   Выигрыши: до x100

🎲 *Кости* - /dice [ставка]
   Бросайте кости против бота
   Минимальная ставка: 20
   Выигрыш: x2 за победу

🔄 *Рулетка* - /roulette [ставка] (скоро)
   Классическая рулетка 0-36
   Ставки на: число, цвет, четность
   Выигрыш: до x36

🚀 *Crash* - /crash [ставка] (скоро)
   Игра на множитель
   Заберите выигрыш до краха
   Множитель: до x10

💰 *Примеры:*
/slot 100
/dice 50
        """
        
        if PLUGIN_MODE:
            send_message({"peer": message_or_params.peer, "message": response})
        else:
            await message_or_params.reply(response, parse_mode="Markdown")
    
    async def handle_slot(self, message_or_params):
        """Обработка команды /slot"""
        if PLUGIN_MODE:
            user_id = message_or_params.peer
            params = message_or_params
            text = params.message if isinstance(params.message, str) else ""
            is_plugin = True
        else:
            user_id = message_or_params.from_user.id
            message = message_or_params
            text = message.text
            is_plugin = False
        
        # Парсим ставку
        try:
            if len(text.split()) > 1:
                bet = int(text.split()[1])
            else:
                bet = 100  # Ставка по умолчанию
        except:
            bet = 100
        
        # Проверяем пользователя
        user_data = self.db.get_user(user_id)
        if not user_data:
            response = "❌ Сначала зарегистрируйтесь: /start"
        elif bet < Config.MIN_BET:
            response = f"❌ Минимальная ставка: {Config.MIN_BET}"
        elif bet > Config.MAX_BET:
            response = f"❌ Максимальная ставка: {Config.MAX_BET}"
        elif user_data["balance"] < bet:
            response = f"❌ Недостаточно средств. Ваш баланс: {user_data['balance']:,}"
        else:
            # Играем
            reels, win_amount, win_message = self.games.play_slots(bet)
            
            # Обновляем баланс
            net_win = win_amount - bet
            self.db.update_balance(
                user_id=user_id,
                amount=net_win,
                transaction_type="game",
                game_type="slot",
                details=f"bet:{bet},win:{win_amount},reels:{''.join(reels)}"
            )
            
            # Получаем обновленные данные
            user_data = self.db.get_user(user_id)
            
            # Проверяем новый титул
            old_title = self.titles.get_balance_title(user_data["balance"] - net_win)
            new_title = self.titles.get_balance_title(user_data["balance"])
            title_update = ""
            
            if old_title["id"] != new_title["id"]:
                title_update = f"\n\n🎉 *НОВЫЙ ТИТУЛ!* {new_title['title']}"
                self.titles.update_user_titles(user_id)
            
            response = f"""
🎰 *ИГРОВЫЕ АВТОМАТЫ*

[ {reels[0]} | {reels[1]} | {reels[2]} ]

💰 Ставка: {bet:,} {Config.CURRENCY_NAME}
{win_message}

{"🎉 ВЫИГРЫШ: +" + str(win_amount) if win_amount > 0 else "💸 ПРОИГРЫШ: -" + str(bet)}

💳 Баланс: {user_data['balance']:,} {Config.CURRENCY_NAME}
{title_update}
            """
        
        if is_plugin:
            send_message({"peer": params.peer, "message": response})
        else:
            await message.reply(response, parse_mode="Markdown")
    
    async def handle_dice(self, message_or_params):
        """Обработка команды /dice"""
        if PLUGIN_MODE:
            user_id = message_or_params.peer
            params = message_or_params
            text = params.message if isinstance(params.message, str) else ""
            is_plugin = True
        else:
            user_id = message_or_params.from_user.id
            message = message_or_params
            text = message.text
            is_plugin = False
        
        # Парсим ставку
        try:
            if len(text.split()) > 1:
                bet = int(text.split()[1])
            else:
                bet = 50  # Ставка по умолчанию
        except:
            bet = 50
        
        # Проверяем пользователя
        user_data = self.db.get_user(user_id)
        if not user_data:
            response = "❌ Сначала зарегистрируйтесь: /start"
        elif bet < 20:
            response = "❌ Минимальная ставка для костей: 20"
        elif user_data["balance"] < bet:
            response = f"❌ Недостаточно средств. Ваш баланс: {user_data['balance']:,}"
        else:
            # Играем
            player_dice, bot_dice, win_amount, message = self.games.play_dice(bet)
            
            # Обновляем баланс
            self.db.update_balance(
                user_id=user_id,
                amount=win_amount,
                transaction_type="game",
                game_type="dice",
                details=f"bet:{bet},player:{player_dice},bot:{bot_dice}"
            )
            
            # Получаем обновленные данные
            user_data = self.db.get_user(user_id)
            
            response = f"""
🎲 *ИГРА В КОСТИ*

🎯 Ваш бросок: {player_dice}
🤖 Бросок бота: {bot_dice}

{message}

💰 Ставка: {bet:,} {Config.CURRENCY_NAME}
{"🎉 ВЫИГРЫШ: +" + str(win_amount) if win_amount > 0 else "💸 ПРОИГРЫШ: -" + str(abs(win_amount)) if win_amount < 0 else "💰 Возврат ставки"}

💳 Баланс: {user_data['balance']:,} {Config.CURRENCY_NAME}
            """
        
        if is_plugin:
            send_message({"peer": params.peer, "message": response})
        else:
            await message.reply(response, parse_mode="Markdown")
    
    async def handle_titles(self, message_or_params):
        """Обработка команды /titles"""
        if PLUGIN_MODE:
            user_id = message_or_params.peer
            params = message_or_params
            is_plugin = True
        else:
            user_id = message_or_params.from_user.id
            message = message_or_params
            is_plugin = False
        
        user_data = self.db.get_user(user_id)
        if not user_data:
            response = "❌ Сначала зарегистрируйтесь: /start"
        else:
            title = self.titles.get_user_full_title(user_id)
            balance_title = self.titles.get_balance_title(user_data["balance"])
            role_info = self.titles.get_user_role(user_id)
            
            # Следующий титул
            next_title = None
            sorted_thresholds = sorted(Config.BALANCE_TITLES.keys())
            for threshold in sorted_thresholds:
                if user_data["balance"] < threshold:
                    next_title = Config.BALANCE_TITLES[threshold]
                    break
            
            response = f"""
🎖️ *ВАШИ ТИТУЛЫ*

🏆 Текущий титул: {title}

💰 *Титул по балансу:*
{balance_title['title']}
{balance_title['description']}

⚡ *Админ роль:*
{role_info['title']}
{role_info['description']}
            """
            
            if next_title:
                needed = next_title[2].split(":")[-1].replace("+", "").strip()
                try:
                    needed_amount = int(''.join(filter(str.isdigit, needed)))
                    remaining = max(0, needed_amount - user_data["balance"])
                    response += f"\n🎯 *Следующий титул:* {next_title[0]}\n📈 Нужно ещё: {remaining:,} {Config.CURRENCY_NAME}"
                except:
                    response += f"\n🎯 *Следующий титул:* {next_title[0]}"
        
        if is_plugin:
            send_message({"peer": params.peer, "message": response})
        else:
            await message.reply(response, parse_mode="Markdown")
    
    async def handle_leaderboard(self, message_or_params):
        """Обработка команды /leaderboard"""
        conn = self.db.get_connection()
        cursor = conn.cursor()
        
        # Топ по балансу
        cursor.execute('''
            SELECT username, first_name, balance 
            FROM users 
            ORDER BY balance DESC 
            LIMIT 10
        ''')
        top_balance = cursor.fetchall()
        
        # Топ по выигрышам
        cursor.execute('''
            SELECT username, first_name, total_wins 
            FROM users 
            ORDER BY total_wins DESC 
            LIMIT 5
        ''')
        top_wins = cursor.fetchall()
        
        conn.close()
        
        response = "🏆 *ТАБЛИЦА ЛИДЕРОВ*\n\n"
        
        response += "💰 *Топ по балансу:*\n"
        for i, (username, first_name, balance) in enumerate(top_balance, 1):
            name = f"@{username}" if username else first_name
            title = self.titles.get_balance_title(balance)
            response += f"{i}. {title['icon']} {name} - {balance:,} {Config.CURRENCY_NAME}\n"
        
        response += "\n🎯 *Топ по победам:*\n"
        for i, (username, first_name, wins) in enumerate(top_wins, 1):
            name = f"@{username}" if username else first_name
            response += f"{i}. {name} - {wins} побед\n"
        
        if PLUGIN_MODE:
            send_message({"peer": message_or_params.peer, "message": response})
        else:
            await message_or_params.reply(response, parse_mode="Markdown")
    
    async def handle_stats(self, message_or_params):
        """Обработка команды /stats"""
        if PLUGIN_MODE:
            user_id = message_or_params.peer
            params = message_or_params
            is_plugin = True
        else:
            user_id = message_or_params.from_user.id
            message = message_or_params
            is_plugin = False
        
        user_data = self.db.get_user(user_id)
        if not user_data:
            response = "❌ Сначала зарегистрируйтесь: /start"
        else:
            total_games = user_data["total_wins"] + user_data["total_losses"]
            win_rate = (user_data["total_wins"] / total_games * 100) if total_games > 0 else 0
            
            response = f"""
📊 *ВАША СТАТИСТИКА*

👤 Игрок: {f'@{user_data["username"]}' if user_data["username"] else user_data["first_name"]}
🎖️ Титул: {self.titles.get_user_full_title(user_id)}
💰 Баланс: {user_data['balance']:,} {Config.CURRENCY_NAME}
📈 Уровень: {user_data['level']} | Опыт: {user_data['xp']}

🎮 *Игровая статистика:*
• Всего игр: {total_games}
• Побед: {user_data['total_wins']} ({win_rate:.1f}%)
• Поражений: {user_data['total_losses']}
• Общая сумма ставок: {user_data['total_bet']:,}

📅 Дата регистрации: {user_data['registered'][:10]}
🔥 Дней подряд: {user_data['daily_streak']}
            """
        
        if is_plugin:
            send_message({"peer": params.peer, "message": response})
        else:
            await message.reply(response, parse_mode="Markdown")
    
    async def handle_admin(self, message_or_params):
        """Обработка команды /admin"""
        if PLUGIN_MODE:
            user_id = message_or_params.peer
            params = message_or_params
            is_plugin = True
        else:
            user_id = message_or_params.from_user.id
            message = message_or_params
            is_plugin = False
        
        # Проверяем права
        role_info = self.titles.get_user_role(user_id)
        if role_info["role"] not in ["owner", "admin"]:
            response = "❌ У вас нет прав доступа к админ панели"
        else:
            # Статистика
            conn = self.db.get_connection()
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*), SUM(balance) FROM users")
            total_users, total_balance = cursor.fetchone()
            conn.close()
            
            response = f"""
⚡ *АДМИН ПАНЕЛЬ*

👤 Ваша роль: {role_info['title']}
🔧 Права: {', '.join(role_info['permissions'])}

📊 *Статистика системы:*
👥 Пользователей: {total_users or 0}
💰 Общий баланс: {total_balance or 0:,} {Config.CURRENCY_NAME}

🔧 *Команды:*
/give @username сумма - Выдать валюту
/top50 - Топ 50 игроков
/stats @username - Статистика игрока
            """
        
        if is_plugin:
            send_message({"peer": params.peer, "message": response})
        else:
            await message.reply(response, parse_mode="Markdown")
    
    def run(self):
        """Запуск бота (только для standalone режима)"""
        if PLUGIN_MODE:
            print("✅ Бот работает как плагин AyuGram/ExtraGram")
            return
        
        print("🎰 Запуск Casino Telegram Bot...")
        from aiogram import executor
        executor.start_polling(self.dp, skip_updates=True)

# ========== ПЛАГИН ДЛЯ AYUGRAM/EXTRAGRAM ==========
if PLUGIN_MODE:
    class CasinoPlugin(BasePlugin):
        def __init__(self):
            self.casino_bot = CasinoBot()
            self.command_handlers = {
                '/start': self.casino_bot.handle_start,
                '/balance': self.casino_bot.handle_balance,
                '/daily': self.casino_bot.handle_daily,
                '/games': self.casino_bot.handle_games,
                '/slot': self.casino_bot.handle_slot,
                '/dice': self.casino_bot.handle_dice,
                '/titles': self.casino_bot.handle_titles,
                '/leaderboard': self.casino_bot.handle_leaderboard,
                '/stats': self.casino_bot.handle_stats,
                '/admin': self.casino_bot.handle_admin,
            }
        
        def on_plugin_load(self):
            """Вызывается при загрузке плагина"""
            self.add_on_send_message_hook()
            print("✅ Casino Bot плагин загружен")
        
        def on_send_message_hook(self, account: int, params: Any) -> HookStrategy:
            """Обработка всех сообщений"""
            msg = params.message if isinstance(params.message, str) else ""
            
            if not msg or not msg.startswith('/'):
                return HookResult()
            
            # Получаем команду
            command = msg.split()[0].lower()
            
            if command in self.command_handlers:
                # Запускаем асинхронный обработчик
                import asyncio
                asyncio.run(self.command_handlers[command](params))
                return HookResult(strategy=HookStrategy.CANCEL)
            
            return HookResult()

# ========== ЗАПУСК ==========
if __name__ == "__main__":
    if PLUGIN_MODE:
        print("Этот файл должен быть загружен как плагин в AyuGram/ExtraGram")
        print("Сохраните как casino_bot.plugin в папке плагинов")
    else:
        # Standalone запуск
        bot = CasinoBot()
        bot.run()
