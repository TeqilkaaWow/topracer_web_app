import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime, timedelta
import logging
import re
import json
import os

logger = logging.getLogger(__name__)

AUTH_FILE = "users_auth.json"


def normalize_phone(phone) -> str:
    """Единая нормализация телефона (формат 7XXXXXXXXXX)."""
    if not phone:
        return ""
    digits = re.sub(r'\D', '', str(phone))
    if not digits:
        return ""
    if digits.startswith('8') and len(digits) == 11:
        digits = '7' + digits[1:]
    if len(digits) == 10:
        digits = '7' + digits
    return digits


def safe_float(val, default=0.0):
    """Безопасно парсит число из строки (например, '12.5 ч' -> 12.5)"""
    if val is None:
        return default
    s = str(val).strip().replace(',', '.')
    s = re.sub(r'[^\d.]', '', s)
    if not s:
        return default
    try:
        return float(s)
    except ValueError:
        return default


def safe_int(val, default=0):
    """Безопасно парсит целое число из строки (например, '120 мин' -> 120)"""
    if val is None:
        return default
    s = re.sub(r'[^\d]', '', str(val))
    if not s:
        return default
    try:
        return int(s)
    except ValueError:
        return default


class Database:
    def __init__(self, config):
        self.config = config
        self.SCOPES = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]

        credentials_file = getattr(config, 'CREDENTIALS_FILE', 'credentials.json')
        self.creds = Credentials.from_service_account_file(credentials_file, scopes=self.SCOPES)
        self.gc = gspread.authorize(self.creds)

        sheet_id = getattr(config, 'GOOGLE_SHEET_ID', "1tFBii2ByZLhOQ4-xBNKlanY-jSr__OiAHF2x8Px_K3Q")
        self.sheet = self.gc.open_by_key(sheet_id)

        # Константы
        self.WELCOME_BONUS_MINUTES = getattr(config, 'WELCOME_BONUS_MINUTES', 30)
        self.BONUS_VALIDITY_DAYS = getattr(config, 'BONUS_VALIDITY_DAYS', 30)
        self.TOURNAMENT_BONUS_MINUTES = getattr(config, 'TOURNAMENT_BONUS_MINUTES', 30)
        self.WELCOME_BONUS_COINS = getattr(config, 'WELCOME_BONUS_COINS', 500)
        self.TOURNAMENT_BONUS_COINS = getattr(config, 'TOURNAMENT_BONUS_COINS', 500)
        self.VISIT_BONUS_COINS = getattr(config, 'VISIT_BONUS_COINS', 50)

        # Заголовки Google Sheets (с пробелами на конце)
        self.HEADER_TOP_RACER_ID = "TopRacerDataBase ID "
        self.HEADER_NICKNAME = "Ник-нейм "
        self.HEADER_PROFILE = "Профиль Телеграмм "
        self.HEADER_REG_DATE = "Дата регистрации "
        self.HEADER_LEVEL = "Уровень "
        self.HEADER_VISITS = "Колличество посещений "
        self.HEADER_TELEGRAM_ID = "Telegram ID "
        self.HEADER_LAST_VISIT = "Последний визит "
        self.HEADER_ADMIN = "Администратор "
        self.HEADER_PHONE = "Номер телефона "
        self.HEADER_TOPCOINS = "TopCoins "
        self.HEADER_BONUS_MINUTES = "Бонусные минуты "
        self.HEADER_BONUS_EXPIRY = "Срок действия бонуса "
        self.HEADER_LAST_ZONE = "Последняя зона "
        self.HEADER_PS_HOURS = "PS Hours "
        self.HEADER_SIM_HOURS = "SimRacing Hours "
        self.HEADER_VR_HOURS = "VR Hours "
        self.HEADER_PC_HOURS = "PC Hours "

        self.EXPECTED_HEADERS = [
            self.HEADER_TOP_RACER_ID, self.HEADER_NICKNAME, self.HEADER_PROFILE,
            self.HEADER_REG_DATE, self.HEADER_LEVEL, self.HEADER_VISITS,
            self.HEADER_TELEGRAM_ID, self.HEADER_LAST_VISIT, self.HEADER_ADMIN,
            self.HEADER_PHONE, self.HEADER_TOPCOINS, self.HEADER_BONUS_MINUTES,
            self.HEADER_BONUS_EXPIRY, "Регистратор ", self.HEADER_LAST_ZONE,
            self.HEADER_PS_HOURS, self.HEADER_SIM_HOURS, self.HEADER_VR_HOURS, self.HEADER_PC_HOURS
        ]

        self.TOURNAMENT_INFO_TEXT = {
            "cs2": {"name": "Counter Strike 2", "emoji": "🎮", "sheet": "CS2_Registrations",
                    "description": "🏆 <b>🔥 Турнир по Counter-Strike 2 — формат 2x2 🔥</b>",
                    "register_text": "🎮 Зарегистрироваться на CS2"},
            "mk": {"name": "Mortal Kombat", "emoji": "🥋", "sheet": "MK_Registrations",
                   "description": "🏆 <b> Турнир по Mortal Kombat 11 🔥</b>",
                   "register_text": "🥋 Зарегистрироваться на Mortal Kombat"},
            "gt": {"name": "Gran Turismo", "emoji": "🏎️", "sheet": "GT_Registrations",
                   "description": "🏎️ <b>Турнир по Gran Turismo 7</b>",
                   "register_text": "🏎️ Зарегистрироваться на Gran Turismo"},
            "ufc": {"name": "UFC 5/6", "emoji": "🥊", "sheet": "UFC_Registrations",
                    "description": "🔥 <b>ТУРНИРЫ ПО UFC 5 И UFC 6</b>",
                    "register_text": "🥊 Зарегистрироваться на UFC"}
        }

        self.BRANCHES = {
            "summer": {"name": "Лето", "address": "Филиал Лето, пр-кт. Московский, 19"},
            "prospekt": {"name": "Проспект", "address": "Филиал Проспект, пр-кт. Ленина, 33"},
            "raduga": {"name": "Радуга", "address": "Филиал Радуга, пр-кт. Шахтёров, 54"}
        }

        self.GT_TRACKS = {
            "monza": {"name": "Монца", "emoji": "🇮🇹"},
            "nurburgring": {"name": "Нюрбургринг", "emoji": "🇩🇪"},
            "spa": {"name": "Спа", "emoji": "🇧🇪"},
            "tokio_expressway": {"name": "Токио Expressway", "emoji": "🇯🇵"},
            "laguna_seca": {"name": "Лагуна Сека", "emoji": "🇺🇸"},
            "fuji": {"name": "Фудзи", "emoji": "🇯🇵"},
            "interlagos": {"name": "Интерлагос", "emoji": "🇧🇷"},
            "bathurst": {"name": "Батхерст", "emoji": "🇦🇺"},
        }

    # ============================================================
    # АВТОРИЗАЦИЯ (users_auth.json)
    # ============================================================

    def _load_auth_data(self):
        if os.path.exists(AUTH_FILE):
            try:
                with open(AUTH_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                logger.error(f"Ошибка чтения {AUTH_FILE}: {e}")
                return {}
        return {}

    def _save_auth_data(self, data):
        with open(AUTH_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def register_auth_user(self, phone, password_hash, user_id, tracerdb_id, nickname):
        try:
            auth_data = self._load_auth_data()
            phone_clean = normalize_phone(phone)
            if not phone_clean:
                return {"success": False, "error": "Пустой номер телефона"}

            if phone_clean in auth_data:
                return {"success": False, "error": "Пользователь уже зарегистрирован"}

            auth_data[phone_clean] = {
                "user_id": user_id,
                "tracerdb_id": tracerdb_id,
                "password_hash": password_hash,
                "phone": phone,
                "nickname": nickname,
                "created_at": datetime.now().isoformat()
            }
            self._save_auth_data(auth_data)
            logger.info(f"✅ Пользователь сохранён в {AUTH_FILE}: {nickname} ({phone_clean})")
            return {"success": True}
        except Exception as e:
            logger.error(f"Ошибка регистрации в auth файле: {e}")
            return {"success": False, "error": str(e)}

    def verify_auth_user(self, phone, password):
        try:
            from werkzeug.security import check_password_hash
            auth_data = self._load_auth_data()
            phone_clean = normalize_phone(phone)

            if not phone_clean:
                return None

            if phone_clean not in auth_data:
                return None

            user_auth = auth_data[phone_clean]
            if not check_password_hash(user_auth['password_hash'], password):
                return None

            logger.info(f"✅ Аутентификация успешна: {user_auth['nickname']} (ID: {user_auth['user_id']})")
            return user_auth
        except Exception as e:
            logger.error(f"Ошибка проверки пароля: {e}")
            return None

    def get_auth_user_by_id(self, user_id):
        try:
            auth_data = self._load_auth_data()
            user_id_str = str(user_id)
            for phone_clean, user_auth in auth_data.items():
                if str(user_auth.get('user_id')) == user_id_str:
                    return user_auth
            return None
        except Exception as e:
            logger.error(f"Ошибка поиска в auth файле: {e}")
            return None

    def save_user_password(self, phone, password_hash, user_id, tracerdb_id, nickname):
        try:
            phone_digits = normalize_phone(phone)
            if not phone_digits:
                return False

            auth_data = self._load_auth_data()
            auth_data[phone_digits] = {
                "user_id": user_id,
                "tracerdb_id": tracerdb_id,
                "password_hash": password_hash,
                "phone": phone,
                "nickname": nickname,
                "created_at": datetime.now().isoformat()
            }
            self._save_auth_data(auth_data)
            return True
        except Exception as e:
            logger.error(f"❌ Ошибка save_user_password: {e}")
            return False

    def update_auth_nickname(self, phone, new_nickname):
        try:
            phone_digits = normalize_phone(phone)
            auth_data = self._load_auth_data()
            if phone_digits in auth_data:
                auth_data[phone_digits]['nickname'] = new_nickname
                self._save_auth_data(auth_data)
                return True
            return False
        except Exception as e:
            logger.error(f"Ошибка обновления ника: {e}")
            return False

    # ============================================================
    # USERS SHEET
    # ============================================================

    def get_or_create_users_sheet(self):
        try:
            return self.sheet.worksheet("Users")
        except gspread.WorksheetNotFound:
            ws = self.sheet.add_worksheet(title="Users", rows="1000", cols="20")
            ws.append_row(self.EXPECTED_HEADERS)
            return ws

    def get_user_history_sheet(self, user_id):
        """Возвращает лист истории. Название листа зависит от переданного ID."""
        try:
            return self.sheet.worksheet(f"User_ID_{user_id}")
        except gspread.WorksheetNotFound:
            # Если листа нет, создаем его с правильными заголовками
            ws = self.sheet.add_worksheet(title=f"User_ID_{user_id}", rows="1000", cols="6")
            ws.append_row(["Дата", "Scanner ID", "Scanner Username", "Администратор", "Зона", "Минуты"])
            return ws

    def get_tournament_registration_sheet(self, tournament_key):
        tournament = self.TOURNAMENT_INFO_TEXT[tournament_key]
        sheet_name = tournament["sheet"]
        try:
            return self.sheet.worksheet(sheet_name)
        except gspread.WorksheetNotFound:
            ws = self.sheet.add_worksheet(title=sheet_name, rows="1000", cols="15")
            ws.append_row(["Дата регистрации", "Имя участника", "Номер телефона", "Филиал", "Турнир",
                           "Статус", "User ID", "Username", "TopCoins начислено", "Бонусные минуты",
                           "Срок действия бонуса"])
            return ws

    def get_lap_times_sheet(self):
        try:
            return self.sheet.worksheet("GranTurismo_LapTimes")
        except gspread.WorksheetNotFound:
            ws = self.sheet.add_worksheet(title="GranTurismo_LapTimes", rows="10000", cols="20")
            ws.append_row(["Дата", "User ID", "Имя пользователя", "Трасса", "Время круга (сек)",
                           "Форматированное время", "Администратор", "Квалификация/Финал"])
            return ws

    def get_next_tracerdb_id(self, users_ws):
        try:
            all_data = users_ws.get_all_values()
            if not all_data or len(all_data) < 2:
                return 1
            max_id = 0
            for row in all_data[1:]:
                if not row:
                    continue
                try:
                    current_id = int(str(row[0]).strip())
                    if current_id > max_id:
                        max_id = current_id
                except (ValueError, TypeError):
                    continue
            return max_id + 1 if max_id > 0 else 1
        except Exception as e:
            logger.error(f"Ошибка получения следующего ID: {e}")
            return 1

    def find_user_by_id(self, user_id, users_ws):
        try:
            all_data = users_ws.get_all_values()
            if not all_data or len(all_data) < 2:
                return None
            user_id_str = str(user_id).strip()
            headers = all_data[0]
            for row in all_data[1:]:
                if not row:
                    continue
                row_id = str(row[0]).strip() if len(row) > 0 else ""
                if row_id == user_id_str:
                    record = {}
                    for i, header in enumerate(headers):
                        # Возвращаем ключи В ТОЧНОСТИ как в Google Sheets (с пробелами)
                        record[header] = row[i] if i < len(row) else ""
                    return record
            return None
        except Exception as e:
            logger.error(f"Ошибка поиска по ID: {e}")
            return None

    def find_user_by_phone(self, phone, users_ws):
        try:
            all_data = users_ws.get_all_values()
            if not all_data or len(all_data) < 2:
                return None
            target_phone_clean = normalize_phone(phone)
            headers = all_data[0]
            phone_col_index = None
            for i, header in enumerate(headers):
                if "телефон" in str(header).lower() or "phone" in str(header).lower():
                    phone_col_index = i
                    break
            if phone_col_index is None:
                return None
            for row in all_data[1:]:
                if not row or len(row) <= phone_col_index:
                    continue
                phone_value = str(row[phone_col_index]).strip()
                if normalize_phone(phone_value) == target_phone_clean:
                    record = {}
                    for i, header in enumerate(headers):
                        record[header] = row[i] if i < len(row) else ""
                    return record
            return None
        except Exception as e:
            logger.error(f"Ошибка поиска по телефону: {e}")
            return None

    # ============================================================
    # ТОПКОИНЫ / МИНУТЫ / БАЛАНСЫ
    # ============================================================

    def get_topcoins(self, user_id):
        try:
            users_ws = self.get_or_create_users_sheet()
            record = self.find_user_by_id(user_id, users_ws)
            if record:
                balance = record.get(self.HEADER_TOPCOINS, 0)
                return safe_int(balance)
            return 0
        except Exception as e:
            logger.error(f"Ошибка получения TopCoins: {e}")
            return 0

    def update_topcoins(self, user_id, amount, operation="add"):
        try:
            users_ws = self.get_or_create_users_sheet()
            all_data = users_ws.get_all_values()
            if not all_data or len(all_data) < 2:
                return None
            user_row = None
            for i, row in enumerate(all_data[1:], start=2):
                if row and str(row[0]).strip() == str(user_id).strip():
                    user_row = i
                    break
            if user_row:
                current_balance = self.get_topcoins(user_id)
                new_balance = current_balance + amount if operation == "add" else max(0, current_balance - amount)
                headers = all_data[0]
                col_letter = None
                for i, h in enumerate(headers):
                    if 'topcoins' in str(h).lower():
                        col_letter = chr(65 + i)
                        break
                if col_letter:
                    users_ws.update(f'{col_letter}{user_row}', [[f"{new_balance} TC"]])
                    return new_balance
            return None
        except Exception as e:
            logger.error(f"Ошибка обновления TopCoins: {e}")
            return None

    def get_bonus_minutes(self, user_id):
        try:
            users_ws = self.get_or_create_users_sheet()
            record = self.find_user_by_id(user_id, users_ws)
            if record:
                minutes = record.get(self.HEADER_BONUS_MINUTES, 0)
                return safe_int(minutes)
            return 0
        except Exception as e:
            logger.error(f"Ошибка получения бонусных минут: {e}")
            return 0

    def add_bonus_minutes(self, user_id, minutes):
        try:
            users_ws = self.get_or_create_users_sheet()
            all_data = users_ws.get_all_values()
            if not all_data or len(all_data) < 2:
                return None, None
            user_row = None
            for i, row in enumerate(all_data[1:], start=2):
                if row and str(row[0]).strip() == str(user_id).strip():
                    user_row = i
                    break
            if user_row:
                current_minutes = self.get_bonus_minutes(user_id)
                new_minutes = current_minutes + minutes
                expiry_date = (datetime.now() + timedelta(days=self.BONUS_VALIDITY_DAYS)).strftime("%d.%m.%Y")

                headers = all_data[0]
                col_letter_min = None
                col_letter_exp = None
                for i, h in enumerate(headers):
                    if 'бонусные минуты' in str(h).lower():
                        col_letter_min = chr(65 + i)
                    if 'срок действия' in str(h).lower():
                        col_letter_exp = chr(65 + i)

                if col_letter_min:
                    users_ws.update(f'{col_letter_min}{user_row}', [[f"{new_minutes} мин"]])
                if col_letter_exp:
                    users_ws.update(f'{col_letter_exp}{user_row}', [[expiry_date]])
                return new_minutes, expiry_date
            return None, None
        except Exception as e:
            logger.error(f"Ошибка добавления бонусных минут: {e}")
            return None, None

    def use_bonus_minutes(self, user_id, minutes_to_use):
        try:
            users_ws = self.get_or_create_users_sheet()
            all_data = users_ws.get_all_values()
            if not all_data or len(all_data) < 2:
                return None
            user_row = None
            for i, row in enumerate(all_data[1:], start=2):
                if row and str(row[0]).strip() == str(user_id).strip():
                    user_row = i
                    break
            if user_row:
                current_minutes = self.get_bonus_minutes(user_id)
                if current_minutes >= minutes_to_use:
                    new_minutes = current_minutes - minutes_to_use
                    headers = all_data[0]
                    col_letter = None
                    for i, h in enumerate(headers):
                        if 'бонусные минуты' in str(h).lower():
                            col_letter = chr(65 + i)
                            break
                    if col_letter:
                        users_ws.update(f'{col_letter}{user_row}', [[f"{new_minutes} мин"]])
                        return new_minutes
                return None
        except Exception as e:
            logger.error(f"Ошибка использования бонусных минут: {e}")
            return None

    # ============================================================
    # РЕГИСТРАЦИЯ И ПОСЕЩЕНИЯ
    # ============================================================

    def register_user(self, nickname, phone, password_hash, registered_by=None):
        try:
            phone_digits = normalize_phone(phone)
            if not phone_digits:
                return {'success': False, 'error': 'Неверный телефон'}

            formatted_phone = f"+{phone_digits[0]} ({phone_digits[1:4]}) {phone_digits[4:7]}-{phone_digits[7:9]}-{phone_digits[9:]}"

            users_ws = self.get_or_create_users_sheet()
            all_data = users_ws.get_all_values()

            if all_data:
                for row in all_data[1:]:
                    if len(row) > 9 and normalize_phone(row[9]) == phone_digits:
                        return {'success': False, 'error': 'Пользователь уже существует'}

            tracerdb_id = self.get_next_tracerdb_id(users_ws)
            reg_date = datetime.now().strftime("%d/%m/%Y %H:%M")
            expiry_date = (datetime.now() + timedelta(days=self.BONUS_VALIDITY_DAYS)).strftime("%d.%m.%Y")
            registered_by_str = str(registered_by) if registered_by else "self"

            # Пишем ровно столько колонок, сколько в EXPECTED_HEADERS (19 штук)
            users_ws.append_row([
                tracerdb_id, nickname, "", reg_date, 1, 0, tracerdb_id, "", "Нет",
                formatted_phone,
                f"{self.WELCOME_BONUS_COINS} TC",
                f"{self.WELCOME_BONUS_MINUTES} мин",
                expiry_date,
                registered_by_str,
                "Неизвестно", 0, 0, 0, 0
            ])

            if not self.save_user_password(formatted_phone, password_hash, tracerdb_id, tracerdb_id, nickname):
                logger.error(f"⚠️ Пользователь {nickname} создан в Sheets, но пароль НЕ сохранён!")

            logger.info(f"✅ Пользователь {nickname} зарегистрирован (ID: {tracerdb_id})")
            return {'success': True, 'user_id': tracerdb_id}
        except Exception as e:
            logger.error(f"Ошибка регистрации: {e}")
            return {'success': False, 'error': str(e)}

    def record_visit_with_zone(self, tracerdb_id, scanner_id, scanner_username,
                               zone_name, minutes_played, is_admin=True):
        try:
            users_ws = self.get_or_create_users_sheet()
            all_data = users_ws.get_all_values()
            if not all_data or len(all_data) < 2:
                return {"success": False, "error": "Таблица пуста"}

            user_row = None
            user_record = {}
            headers = all_data[0]

            # Ищем строку с пользователем
            for i, row in enumerate(all_data[1:], start=2):
                if row and str(row[0]).strip() == str(tracerdb_id).strip():
                    user_row = i
                    for j, header in enumerate(headers):
                        user_record[header] = row[j] if j < len(row) else ""
                    break

            if not user_row:
                return {"success": False, "error": "Пользователь не найден"}

            # Ищем буквы колонок по заголовкам
            cols = {'level': None, 'visits': None, 'last_visit': None, 'topcoins': None,
                    'last_zone': None, 'ps': None, 'sim': None, 'vr': None, 'pc': None}

            for i, h in enumerate(headers):
                h_lower = str(h).lower().strip()
                col_letter = chr(65 + i)

                if 'уровен' in h_lower:
                    cols['level'] = col_letter
                elif 'посещен' in h_lower:
                    cols['visits'] = col_letter
                elif 'последний визит' in h_lower:
                    cols['last_visit'] = col_letter
                elif 'topcoins' in h_lower:
                    cols['topcoins'] = col_letter
                elif 'последняя зона' in h_lower:
                    cols['last_zone'] = col_letter
                elif 'ps hours' in h_lower:
                    cols['ps'] = col_letter
                elif 'simracing hours' in h_lower or 'sim hours' in h_lower:
                    cols['sim'] = col_letter
                elif 'vr hours' in h_lower:
                    cols['vr'] = col_letter
                elif 'pc hours' in h_lower:
                    cols['pc'] = col_letter

            # 1. Обновляем базовые поля
            user_id = user_record.get(self.HEADER_TELEGRAM_ID, tracerdb_id)
            current_visits = safe_int(user_record.get(self.HEADER_VISITS, 0))
            new_visits = current_visits + 1
            level = (new_visits // 10) + 1
            current_time = datetime.now().strftime("%d.%m.%Y %H:%M")

            if cols['level']: users_ws.update(f'{cols["level"]}{user_row}', [[level]])
            if cols['visits']: users_ws.update(f'{cols["visits"]}{user_row}', [[new_visits]])
            if cols['last_visit']: users_ws.update(f'{cols["last_visit"]}{user_row}', [[current_time]])

            current_topcoins = self.get_topcoins(user_id)
            new_topcoins = current_topcoins + self.VISIT_BONUS_COINS
            if cols['topcoins']: users_ws.update(f'{cols["topcoins"]}{user_row}', [[f"{new_topcoins} TC"]])

            # 2. Обновляем последнюю зону
            if cols['last_zone']:
                users_ws.update(f'{cols["last_zone"]}{user_row}', [[zone_name]])

            # 3. Обновляем часы в зоне
            zone_key = 'ps' if 'playstation' in zone_name.lower() else \
                'sim' if 'sim' in zone_name.lower() else \
                    'vr' if 'vr' in zone_name.lower() else 'pc'

            added_hours = round(float(minutes_played) / 60.0, 3)

            if cols[zone_key]:
                # Ищем точное имя колонки для парсинга
                header_name = None
                for h in headers:
                    if (zone_key == 'ps' and 'ps hours' in h.lower()) or \
                            (zone_key == 'sim' and ('simracing hours' in h.lower() or 'sim hours' in h.lower())) or \
                            (zone_key == 'vr' and 'vr hours' in h.lower()) or \
                            (zone_key == 'pc' and 'pc hours' in h.lower()):
                        header_name = h
                        break

                current_hours = safe_float(user_record.get(header_name, '0'))
                new_hours = round(current_hours + added_hours, 3)
                users_ws.update(f'{cols[zone_key]}{user_row}', [[new_hours]])

            # 4. Запись в историю
            user_ws = self.get_user_history_sheet(user_id)
            user_ws.append_row([current_time, scanner_id, scanner_username,
                                "Да" if is_admin else "Нет", zone_name, minutes_played])

            return {
                "success": True,
                "username": user_record.get(self.HEADER_NICKNAME, "Неизвестно"),
                "topcoins_earned": self.VISIT_BONUS_COINS,
                "topcoins_balance": new_topcoins,
                "added_hours": added_hours,
            }
        except Exception as e:
            logger.error(f"Ошибка записи с зоной: {e}")
            return {"success": False, "error": str(e)}

    def record_visit(self, tracerdb_id, scanner_id, scanner_username, is_admin=False):
        try:
            users_ws = self.get_or_create_users_sheet()
            all_data = users_ws.get_all_values()
            if not all_data or len(all_data) < 2:
                return {"success": False, "error": "Таблица пуста"}

            user_row = None
            user_record = {}
            headers = all_data[0]

            for i, row in enumerate(all_data[1:], start=2):
                if row and str(row[0]).strip() == str(tracerdb_id).strip():
                    user_row = i
                    for j, header in enumerate(headers):
                        user_record[header] = row[j] if j < len(row) else ""
                    break

            if not user_row:
                return {"success": False, "error": "Пользователь не найден"}

            user_id = user_record.get(self.HEADER_TELEGRAM_ID, tracerdb_id)
            current_visits = safe_int(user_record.get(self.HEADER_VISITS, 0))
            new_visits = current_visits + 1
            level = (new_visits // 10) + 1
            current_time = datetime.now().strftime("%d.%m.%Y %H:%M")

            cols = {'level': None, 'visits': None, 'last_visit': None, 'admin': None, 'topcoins': None}
            for i, h in enumerate(headers):
                h_lower = str(h).lower()
                if 'уровен' in h_lower:
                    cols['level'] = chr(65 + i)
                elif 'посещен' in h_lower:
                    cols['visits'] = chr(65 + i)
                elif 'последний визит' in h_lower:
                    cols['last_visit'] = chr(65 + i)
                elif 'администратор' in h_lower:
                    cols['admin'] = chr(65 + i)
                elif 'topcoins' in h_lower:
                    cols['topcoins'] = chr(65 + i)

            if cols['level']: users_ws.update(f'{cols["level"]}{user_row}', [[level]])
            if cols['visits']: users_ws.update(f'{cols["visits"]}{user_row}', [[new_visits]])
            if cols['last_visit']: users_ws.update(f'{cols["last_visit"]}{user_row}', [[current_time]])

            current_topcoins = self.get_topcoins(user_id)
            new_topcoins = current_topcoins + self.VISIT_BONUS_COINS
            if cols['topcoins']: users_ws.update(f'{cols["topcoins"]}{user_row}', [[f"{new_topcoins} TC"]])

            user_ws = self.get_user_history_sheet(user_id)
            user_ws.append_row([current_time, scanner_id, scanner_username, "Да" if is_admin else "Нет"])

            return {
                "success": True,
                "tracerdb_id": tracerdb_id,
                "total_visits": new_visits,
                "level": level,
                "username": user_record.get(self.HEADER_NICKNAME, "Неизвестно"),
                "topcoins_earned": self.VISIT_BONUS_COINS,
                "topcoins_balance": new_topcoins
            }
        except Exception as e:
            logger.error(f"Ошибка записи посещения: {e}")
            return {"success": False, "error": str(e)}

    def get_user_history(self, user_id):
        """Получает историю посещений напрямую из ячеек листа."""
        try:
            sheet_name = f"User_ID_{user_id}"
            user_ws = self.sheet.worksheet(sheet_name)

            # Читаем все значения построчно (список списков)
            all_values = user_ws.get_all_values()

            # Если таблица пустая
            if not all_values or len(all_values) < 2:
                return []

            # Берем заголовки из первой строки
            headers = all_values[0]
            records = []

            # Идем со второй строки (пропускаем заголовки)
            for row in all_values[1:]:
                # Пропускаем пустые строки
                if not any(row):
                    continue

                # Собираем словарь вручную, чтобы избежать глюков gspread
                record = {}
                for i, header in enumerate(headers):
                    if i < len(row):
                        record[header] = row[i]
                    else:
                        record[header] = ""
                records.append(record)

            return records
        except gspread.WorksheetNotFound:
            return []
        except Exception as e:
            logger.error(f"Ошибка загрузки истории для {user_id}: {e}")
            return []

    # ============================================================
    # ЗОНЫ
    # ============================================================

    def get_zone_stats(self, user_id):
        try:
            users_ws = self.get_or_create_users_sheet()
            all_data = users_ws.get_all_values()
            if not all_data or len(all_data) < 2:
                return self._default_zone_stats()

            headers = all_data[0]
            user_row = None
            for row in all_data[1:]:
                if row and str(row[0]).strip() == str(user_id).strip():
                    user_row = row
                    break

            if not user_row:
                return self._default_zone_stats()

            # Ищем индексы колонок
            indices = {'last_zone': -1, 'ps': -1, 'sim': -1, 'vr': -1, 'pc': -1}
            for i, h in enumerate(headers):
                h_lower = str(h).lower()
                if 'последняя зона' in h_lower:
                    indices['last_zone'] = i
                elif 'ps hours' in h_lower:
                    indices['ps'] = i
                elif 'simracing hours' in h_lower or 'sim hours' in h_lower:
                    indices['sim'] = i
                elif 'vr hours' in h_lower:
                    indices['vr'] = i
                elif 'pc hours' in h_lower:
                    indices['pc'] = i

            def get_val(key, default=0.0):
                idx = indices[key]
                if idx != -1 and idx < len(user_row):
                    val = str(user_row[idx]).replace(',', '.').strip()
                    if key == 'last_zone':
                        return val if val else 'Неизвестно'
                    try:
                        return float(val) if val else default
                    except ValueError:
                        return default
                return default if key != 'last_zone' else 'Неизвестно'

            return {
                'last_zone': get_val('last_zone', 'Неизвестно'),
                'ps_hours': get_val('ps'),
                'sim_hours': get_val('sim'),
                'vr_hours': get_val('vr'),
                'pc_hours': get_val('pc'),
            }
        except Exception as e:
            logger.error(f"Ошибка получения статистики по зонам: {e}")
            return self._default_zone_stats()

    def _default_zone_stats(self):
        return {
            'last_zone': 'Неизвестно',
            'ps_hours': 0.0,
            'sim_hours': 0.0,
            'vr_hours': 0.0,
            'pc_hours': 0.0
        }

    # ============================================================
    # ДРУЗЬЯ
    # ============================================================

    def get_or_create_friends_sheet(self):
        try:
            return self.sheet.worksheet("Friends")
        except gspread.WorksheetNotFound:
            ws = self.sheet.add_worksheet(title="Friends", rows="1000", cols="3")
            ws.append_row(["user_id", "friend_id", "added_date"])
            return ws

    def get_user_friends(self, user_id):
        try:
            friends_ws = self.get_or_create_friends_sheet()
            records = friends_ws.get_all_records()
            friends = []
            for record in records:
                if str(record.get('user_id', '')) == str(user_id):
                    friend_id = record.get('friend_id')
                    if friend_id:
                        try:
                            friend_id = int(friend_id)
                            users_ws = self.get_or_create_users_sheet()
                            friend_record = self.find_user_by_id(friend_id, users_ws)
                            if friend_record:
                                friends.append({
                                    'id': friend_id,
                                    'nickname': friend_record.get(self.HEADER_NICKNAME, 'Неизвестно'),
                                    'avatar_url': f"/static/uploads/avatars/avatar_{friend_id}.png"
                                })
                        except (ValueError, TypeError):
                            pass
            return friends
        except Exception as e:
            logger.error(f"Ошибка получения друзей: {e}")
            return []

    def get_user_friends_count(self, user_id):
        try:
            friends_ws = self.get_or_create_friends_sheet()
            records = friends_ws.get_all_records()
            return sum(1 for r in records if str(r.get('user_id', '')) == str(user_id))
        except Exception as e:
            logger.error(f"Ошибка подсчета друзей: {e}")
            return 0

    def is_friend(self, user_id, friend_id):
        try:
            friends_ws = self.get_or_create_friends_sheet()
            records = friends_ws.get_all_records()
            for record in records:
                if (str(record.get('user_id', '')) == str(user_id) and
                        str(record.get('friend_id', '')) == str(friend_id)):
                    return True
            return False
        except Exception as e:
            logger.error(f"Ошибка проверки дружбы: {e}")
            return False

    def add_friend(self, user_id, friend_id):
        try:
            if self.is_friend(user_id, friend_id): return False
            if str(user_id) == str(friend_id): return False
            friends_ws = self.get_or_create_friends_sheet()
            added_date = datetime.now().strftime("%d/%m/%Y %H:%M")
            friends_ws.append_row([int(user_id), int(friend_id), added_date])
            return True
        except Exception as e:
            logger.error(f"Ошибка добавления друга: {e}")
            return False

    def remove_friend(self, user_id, friend_id):
        try:
            friends_ws = self.get_or_create_friends_sheet()
            all_data = friends_ws.get_all_values()
            if not all_data or len(all_data) < 2: return False
            for i, row in enumerate(all_data[1:], start=2):
                if (len(row) >= 2 and str(row[0]).strip() == str(user_id).strip() and str(row[1]).strip() == str(
                        friend_id).strip()):
                    friends_ws.delete_rows(i, i)
                    return True
            return False
        except Exception as e:
            logger.error(f"Ошибка удаления друга: {e}")
            return False

    # ============================================================
    # РЕКОРДЫ / ТУРНИРЫ
    # ============================================================

    def save_lap_time(self, user_id, username, track_key, lap_time_seconds, admin_id, is_qualification=True):
        try:
            ws = self.get_lap_times_sheet()
            track = self.GT_TRACKS.get(track_key, {"name": track_key})
            minutes = int(lap_time_seconds // 60)
            secs = lap_time_seconds % 60
            formatted_time = f"{minutes}:{secs:06.3f}"
            session_type = "Квалификация" if is_qualification else "Финал"
            current_time = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
            ws.append_row([current_time, str(user_id), username, track["name"],
                           lap_time_seconds, formatted_time, str(admin_id), session_type])
            return {"success": True, "formatted_time": formatted_time}
        except Exception as e:
            logger.error(f"Ошибка сохранения времени круга: {e}")
            return {"success": False, "error": str(e)}

    def get_track_records(self, track_key, limit=10):
        try:
            ws = self.get_lap_times_sheet()
            records = ws.get_all_records()
            track = self.GT_TRACKS.get(track_key, {"name": track_key})
            track_records = []
            for record in records:
                if record.get("Трасса", "") == track["name"]:
                    try:
                        t = float(record.get("Время круга (сек)", 0) or 0)
                    except (ValueError, TypeError):
                        continue
                    track_records.append({
                        "username": record.get("Имя пользователя", "Неизвестно"),
                        "time": t,
                        "formatted": record.get("Форматированное время", ""),
                        "date": record.get("Дата", ""),
                    })
            track_records.sort(key=lambda x: x["time"])
            return track_records[:limit]
        except Exception as e:
            logger.error(f"Ошибка получения рекордов: {e}")
            return []

    def save_tournament_registration(self, tournament_key, name, phone, branch_key, user_id, username):
        try:
            tournament = self.TOURNAMENT_INFO_TEXT[tournament_key]
            branch = self.BRANCHES[branch_key]
            ws = self.get_tournament_registration_sheet(tournament_key)
            reg_date = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
            expiry_date = (datetime.now() + timedelta(days=self.BONUS_VALIDITY_DAYS)).strftime("%d.%m.%Y")
            ws.append_row([reg_date, name, phone, branch["name"], tournament["name"],
                           "Зарегистрирован", str(user_id), username or "Нет username",
                           f"+{self.TOURNAMENT_BONUS_COINS} TC",
                           f"+{self.TOURNAMENT_BONUS_MINUTES} мин", expiry_date])
            return {
                "success": True, "tournament": tournament["name"],
                "branch": branch["name"], "branch_address": branch["address"],
                "name": name, "phone": phone, "reg_date": reg_date
            }
        except Exception as e:
            return {"success": False, "error": str(e)}

    def calculate_progress(self, total_visits):
        current_level = (total_visits // 10) + 1
        visits_in_current_level = total_visits % 10
        visits_to_next_level = 10 - visits_in_current_level if visits_in_current_level > 0 else 0
        progress_percentage = (visits_in_current_level / 10) * 100
        filled = '▓' * visits_in_current_level
        empty = '░' * (10 - visits_in_current_level)
        progress_bar = f"[{filled}{empty}]"
        return {
            "current_level": current_level,
            "visits_in_level": visits_in_current_level,
            "visits_to_next": visits_to_next_level,
            "progress_percentage": progress_percentage,
            "progress_bar": progress_bar
        }

    def get_or_create_lap_times_sheet(self):
        try:
            return self.sheet.worksheet("LapTimes")
        except gspread.WorksheetNotFound:
            ws = self.sheet.add_worksheet(title="LapTimes", rows="1000", cols="6")
            ws.append_row(["user_id", "nickname", "track_key", "lap_time_seconds",
                           "lap_time_formatted", "set_date"])
            return ws

    def save_user_lap_time(self, user_id, track_key, lap_time_seconds, lap_time_formatted):
        try:
            lap_ws = self.get_or_create_lap_times_sheet()
            users_ws = self.get_or_create_users_sheet()
            record = self.find_user_by_id(user_id, users_ws)
            nickname = record.get(self.HEADER_NICKNAME, 'Неизвестно') if record else 'Неизвестно'

            all_data = lap_ws.get_all_values()
            existing_row = None
            if all_data and len(all_data) > 1:
                for i, row in enumerate(all_data[1:], start=2):
                    if (len(row) >= 3 and str(row[0]) == str(user_id) and str(row[2]) == track_key):
                        existing_row = i
                        try:
                            old_time = float(row[3])
                        except (ValueError, TypeError):
                            old_time = float('inf')
                        if old_time > lap_time_seconds:
                            lap_ws.update(f'D{i}', [[lap_time_seconds]])
                            lap_ws.update(f'E{i}', [[lap_time_formatted]])
                            lap_ws.update(f'F{i}', [[datetime.now().strftime("%d/%m/%Y %H:%M")]])
                            return {'success': True, 'updated': True}
                        return {'success': False, 'error': 'Текущее время лучше'}

            if not existing_row:
                lap_ws.append_row([user_id, nickname, track_key, lap_time_seconds,
                                   lap_time_formatted, datetime.now().strftime("%d/%m/%Y %H:%M")])
                return {'success': True, 'updated': False}
            return {'success': False, 'error': 'Ошибка'}
        except Exception as e:
            logger.error(f"Ошибка записи времени круга: {e}")
            return {'success': False, 'error': str(e)}

    def get_user_lap_times(self, user_id):
        try:
            lap_ws = self.get_or_create_lap_times_sheet()
            all_data = lap_ws.get_all_values()
            lap_times = []
            if all_data and len(all_data) > 1:
                for row in all_data[1:]:
                    if len(row) >= 5 and str(row[0]) == str(user_id):
                        try:
                            lap_times.append({
                                'track_key': row[2],
                                'lap_time_seconds': float(row[3]),
                                'lap_time_formatted': row[4],
                                'set_date': row[5] if len(row) > 5 else ''
                            })
                        except (ValueError, TypeError):
                            continue
            return lap_times
        except Exception as e:
            logger.error(f"Ошибка получения времен кругов: {e}")
            return []

    def get_track_leaderboard(self, track_key, limit=10):
        try:
            lap_ws = self.get_or_create_lap_times_sheet()
            all_data = lap_ws.get_all_values()
            leaderboard = []
            if all_data and len(all_data) > 1:
                for row in all_data[1:]:
                    if len(row) >= 5 and str(row[2]) == track_key:
                        try:
                            leaderboard.append({
                                'user_id': int(row[0]),
                                'nickname': row[1],
                                'lap_time_seconds': float(row[3]),
                                'lap_time_formatted': row[4],
                                'set_date': row[5] if len(row) > 5 else ''
                            })
                        except (ValueError, TypeError):
                            continue
            leaderboard.sort(key=lambda x: x['lap_time_seconds'])
            return leaderboard[:limit]
        except Exception as e:
            logger.error(f"Ошибка получения таблицы лидеров: {e}")
            return []

    def find_users_by_phone_suffix(self, suffix, users_ws):
        """Ищет всех пользователей, чей номер заканчивается на suffix"""
        try:
            all_data = users_ws.get_all_values()
            if not all_data or len(all_data) < 2:
                return []

            headers = all_data[0]
            phone_col_index = -1
            for i, h in enumerate(headers):
                if 'телефон' in str(h).lower() or 'phone' in str(h).lower():
                    phone_col_index = i
                    break

            if phone_col_index == -1:
                return []

            suffix_digits = re.sub(r'\D', '', str(suffix))
            if not suffix_digits:
                return []

            results = []
            for row in all_data[1:]:
                if not row or len(row) <= phone_col_index:
                    continue

                phone_val = str(row[phone_col_index])
                phone_clean = normalize_phone(phone_val)

                # Проверяем, есть ли введенные цифры в конце номера
                if suffix_digits in phone_clean:
                    record = {}
                    for i, header in enumerate(headers):
                        record[header] = row[i] if i < len(row) else ""

                    results.append({
                        'id': str(row[0]).strip(),
                        'nickname': record.get(self.HEADER_NICKNAME, 'Неизвестно'),
                        'phone': phone_val,
                        'level': safe_int(record.get(self.HEADER_LEVEL, 1), default=1)
                    })
            return results
        except Exception as e:
            logger.error(f"Ошибка поиска по суффиксу: {e}")
            return []