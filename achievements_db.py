"""
База данных наград и достижений пользователей
"""
import sqlite3
import os
import logging
from datetime import datetime

logger = logging.getLogger(__name__)
DB_PATH = "achievements.db"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    """Инициализация таблиц наград и побед"""
    conn = get_db()

    # Таблица наград (achievements)
    conn.execute('''
        CREATE TABLE IF NOT EXISTS achievements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            achievement_type TEXT NOT NULL,
            achievement_name TEXT NOT NULL,
            description TEXT,
            earned_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, achievement_type)
        )
    ''')

    # Таблица побед в турнирах (wins)
    conn.execute('''
        CREATE TABLE IF NOT EXISTS tournament_wins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            tournament_name TEXT NOT NULL,
            tournament_date TEXT NOT NULL,
            place INTEGER NOT NULL,
            prize TEXT,
            earned_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Индексы для ускорения поиска
    conn.execute('CREATE INDEX IF NOT EXISTS idx_achievements_user ON achievements(user_id)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_wins_user ON tournament_wins(user_id)')

    conn.commit()
    conn.close()
    logger.info("✅ База данных наград и достижений инициализирована")


def add_achievement(user_id, achievement_type, achievement_name, description=""):
    """Добавить достижение пользователю"""
    try:
        conn = get_db()
        conn.execute('''
            INSERT OR IGNORE INTO achievements (user_id, achievement_type, achievement_name, description)
            VALUES (?, ?, ?, ?)
        ''', (user_id, achievement_type, achievement_name, description))
        conn.commit()
        conn.close()
        logger.info(f"✅ Достижение {achievement_type} добавлено пользователю {user_id}")
        return True
    except Exception as e:
        logger.error(f"Ошибка добавления достижения: {e}")
        return False


def get_user_achievements(user_id):
    """Получить все достижения пользователя"""
    try:
        conn = get_db()
        achievements = conn.execute('''
            SELECT * FROM achievements WHERE user_id = ? ORDER BY earned_date DESC
        ''', (user_id,)).fetchall()
        conn.close()
        return [dict(row) for row in achievements]
    except Exception as e:
        logger.error(f"Ошибка получения достижений: {e}")
        return []


def get_achievements_count(user_id):
    """Получить количество достижений пользователя"""
    try:
        conn = get_db()
        count = conn.execute('''
            SELECT COUNT(*) as count FROM achievements WHERE user_id = ?
        ''', (user_id,)).fetchone()['count']
        conn.close()
        return count
    except Exception as e:
        logger.error(f"Ошибка подсчета достижений: {e}")
        return 0


def add_tournament_win(user_id, tournament_name, tournament_date, place, prize=""):
    """Добавить победу в турнире"""
    try:
        conn = get_db()
        conn.execute('''
            INSERT INTO tournament_wins (user_id, tournament_name, tournament_date, place, prize)
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, tournament_name, tournament_date, place, prize))
        conn.commit()
        conn.close()
        logger.info(f"✅ Победа в турнире {tournament_name} добавлена пользователю {user_id}")
        return True
    except Exception as e:
        logger.error(f"Ошибка добавления победы: {e}")
        return False


def get_user_wins(user_id):
    """Получить все победы пользователя"""
    try:
        conn = get_db()
        wins = conn.execute('''
            SELECT * FROM tournament_wins WHERE user_id = ? ORDER BY earned_date DESC
        ''', (user_id,)).fetchall()
        conn.close()
        return [dict(row) for row in wins]
    except Exception as e:
        logger.error(f"Ошибка получения побед: {e}")
        return []


def get_wins_count(user_id):
    """Получить количество побед пользователя"""
    try:
        conn = get_db()
        count = conn.execute('''
            SELECT COUNT(*) as count FROM tournament_wins WHERE user_id = ?
        ''', (user_id,)).fetchone()['count']
        conn.close()
        return count
    except Exception as e:
        logger.error(f"Ошибка подсчета побед: {e}")
        return 0


def get_user_stats(user_id):
    """Получить полную статистику пользователя"""
    return {
        'achievements_count': get_achievements_count(user_id),
        'wins_count': get_wins_count(user_id),
        'achievements': get_user_achievements(user_id),
        'wins': get_user_wins(user_id)
    }