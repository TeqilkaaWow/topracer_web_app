# client_app.py (дополнение)
import logging
from functools import wraps
from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, request, session, jsonify
from flask_login import login_required, current_user

from database import Database, normalize_phone
from achievements_db import get_user_stats
from tournaments import get_user_tournament_history, get_tournament_leaderboard
from news_db import get_posts, is_liked, get_comments
from config import Config

logger = logging.getLogger(__name__)

client_bp = Blueprint('client', __name__, url_prefix='/client', template_folder='templates/client')
db = Database(Config)

# Кэш для предотвращения 429
_cached_stats = {}
_cached_profile = {}


def get_user_stats_cached(user_id):
    now = datetime.now().timestamp()
    if user_id in _cached_stats:
        data, ts = _cached_stats[user_id]
        if now - ts < 60:
            return data
    data = get_user_stats(user_id)
    _cached_stats[user_id] = (data, now)
    return data


# ============================================================
# ГЛАВНАЯ
# ============================================================
@client_bp.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('client.dashboard'))
    return render_template('index_client.html')


# ============================================================
# ЛИЧНЫЙ КАБИНЕТ
# ============================================================
@client_bp.route('/dashboard')
@login_required
def dashboard():
    users_ws = db.get_or_create_users_sheet()
    record = db.find_user_by_id(current_user.id, users_ws)

    if not record:
        flash('Профиль не найден', 'error')
        return redirect(url_for('logout'))

    level = int(record.get(db.HEADER_LEVEL, 1) or 1)
    visits = int(record.get(db.HEADER_VISITS, 0) or 0)
    stats = get_user_stats_cached(current_user.id)
    avatar_url = getattr(current_user, 'avatar_url', None)

    return render_template('dashboard_client.html',
                           nickname=current_user.nickname,
                           tracerdb_id=current_user.id,
                           level=level,
                           visits=visits,
                           stats=stats,
                           avatar_url=avatar_url)


# ============================================================
# ТУРНИРЫ
# ============================================================
@client_bp.route('/tournaments')
@login_required
def tournaments():
    """Список турниров"""
    return render_template('tournaments_client.html', tournaments=db.TOURNAMENT_INFO_TEXT)


@client_bp.route('/tournaments/<tournament_key>')
@login_required
def tournament_detail(tournament_key):
    """Детали конкретного турнира + лидерборд"""
    if tournament_key not in db.TOURNAMENT_INFO_TEXT:
        flash('Турнир не найден', 'error')
        return redirect(url_for('client.tournaments'))

    tournament = db.TOURNAMENT_INFO_TEXT[tournament_key]

    # Получаем лидерборд
    try:
        leaderboard = get_tournament_leaderboard(db, tournament_key)
    except Exception as e:
        logger.error(f"Ошибка лидерборда: {e}")
        leaderboard = []

    # История текущего пользователя
    try:
        user_history = get_user_tournament_history(db, current_user.id)
    except Exception:
        user_history = []

    return render_template('tournament_detail_client.html',
                           tournament=tournament,
                           tournament_key=tournament_key,
                           leaderboard=leaderboard,
                           user_history=user_history)


# ============================================================
# РЕКОРДЫ
# ============================================================
@client_bp.route('/records')
@login_required
def records():
    """Список трасс"""
    return render_template('records_client.html', tracks=db.GT_TRACKS)


@client_bp.route('/records/<track_key>')
@login_required
def track_records(track_key):
    """Рекорды конкретной трассы"""
    if track_key not in db.GT_TRACKS:
        flash('Трасса не найдена', 'error')
        return redirect(url_for('client.records'))

    records = db.get_track_records(track_key, limit=10)
    track = db.GT_TRACKS[track_key]

    return render_template('records_client.html',
                           track=track,
                           records=records,
                           tracks=db.GT_TRACKS,
                           current_track=track_key)


# ============================================================
# НОВОСТИ
# ============================================================
@client_bp.route('/news')
@login_required
def news():
    """Лента новостей"""
    posts = get_posts(limit=20)
    for post in posts:
        post['is_liked'] = is_liked(post['id'], current_user.id)
        post['comments'] = get_comments(post['id'], limit=3)
    return render_template('news_client.html', posts=posts)


# ============================================================
# ПРОФИЛЬ
# ============================================================
@client_bp.route('/profile')
@login_required
def profile():
    """Страница профиля с крупной кнопкой смены пароля"""
    users_ws = db.get_or_create_users_sheet()
    record = db.find_user_by_id(current_user.id, users_ws)

    if not record:
        flash('Профиль не найден', 'error')
        return redirect(url_for('client.dashboard'))

    tracerdb_id = record.get(db.HEADER_TOP_RACER_ID) or current_user.id
    nickname = record.get(db.HEADER_NICKNAME, 'Пользователь')
    phone = record.get(db.HEADER_PHONE, 'Не указан')
    level = int(record.get(db.HEADER_LEVEL, 1) or 1)
    visits = int(record.get(db.HEADER_VISITS, 0) or 0)
    is_admin = str(record.get(db.HEADER_ADMIN, '')).strip() == "Да"
    reg_date = record.get(db.HEADER_REG_DATE, '')
    last_visit = record.get(db.HEADER_LAST_VISIT, '')
    topcoins = db.get_topcoins(current_user.id)
    bonus_minutes = db.get_bonus_minutes(current_user.id)
    bonus_expiry = record.get(db.HEADER_BONUS_EXPIRY, '')
    avatar_url = getattr(current_user, 'avatar_url', None)

    # Друзья
    try:
        from database import get_user_friends_count
        friends_count = get_user_friends_count(db, current_user.id)
    except Exception:
        friends_count = 0

    return render_template('profile_client.html',
                           tracerdb_id=tracerdb_id,
                           nickname=nickname,
                           phone=phone,
                           level=level,
                           visits=visits,
                           is_admin=is_admin,
                           reg_date=reg_date,
                           last_visit=last_visit,
                           topcoins=topcoins,
                           bonus_minutes=bonus_minutes,
                           bonus_expiry=bonus_expiry,
                           avatar_url=avatar_url,
                           friends_count=friends_count)


# ============================================================
# API ДЛЯ УВЕДОМЛЕНИЙ (защита от спама запросами)
# ============================================================
@client_bp.route('/api/notifications/count')
@login_required
def api_notif_count():
    try:
        from notifications_db import get_unread_count
        count = get_unread_count(current_user.id)
        return jsonify({"count": count})
    except Exception as e:
        logger.error(f"Ошибка API notif count: {e}")
        return jsonify({"count": 0})

from chat_db import get_conversations, get_messages, get_user_nickname, is_user_online, update_last_seen, save_user, mark_as_read, send_message

@client_bp.route('/chat')
@login_required
def chat_list():
    """Список диалогов"""
    try:
        update_last_seen(current_user.id)
        save_user(current_user.id, current_user.nickname)
        conversations = get_conversations(current_user.id)

        chats = []
        for conv in conversations:
            friend_id = conv['friend_id']
            nickname = get_user_nickname(friend_id) or f"Пользователь #{friend_id}"
            online = is_user_online(friend_id)
            chats.append({
                'friend_id': friend_id,
                'nickname': nickname,
                'last_message': conv['last_message'],
                'last_message_time': conv['last_message_time'],
                'unread_count': conv['unread_count'],
                'online': online
            })
        return render_template('chat_client.html', chats=chats)
    except Exception as e:
        logger.error(f"Ошибка chat_list: {e}")
        return render_template('chat_client.html', chats=[])

@client_bp.route('/chat/<int:friend_id>')
@login_required
def chat_room(friend_id):
    """Комната чата"""
    try:
        update_last_seen(current_user.id)
        save_user(current_user.id, current_user.nickname)
        mark_as_read(current_user.id, friend_id)

        friend_nickname = get_user_nickname(friend_id) or f"Пользователь #{friend_id}"
        friend_online = is_user_online(friend_id)
        messages = get_messages(current_user.id, friend_id, limit=200)

        return render_template('chat_room_client.html',
                               friend_id=friend_id,
                               friend_nickname=friend_nickname,
                               friend_online=friend_online,
                               messages=messages)
    except Exception as e:
        logger.error(f"Ошибка chat_room: {e}")
        flash('Ошибка загрузки чата', 'error')
        return redirect(url_for('client.chat_list'))