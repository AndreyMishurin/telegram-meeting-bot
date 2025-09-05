from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import time
from typing import List, Optional

import yaml
from zoneinfo import ZoneInfo

WEEKDAY_TO_INDEX = {
    "mon": 0,
    "tue": 1,
    "wed": 2,
    "thu": 3,
    "fri": 4,
    "sat": 5,
    "sun": 6,
    # Russian shortcuts
    "пн": 0,
    "вт": 1,
    "ср": 2,
    "чт": 3,
    "пт": 4,
    "сб": 5,
    "вс": 6,
}

INDEX_TO_WEEKDAY_RU = {
    0: "Пн",
    1: "Вт",
    2: "Ср",
    3: "Чт",
    4: "Пт",
    5: "Сб",
    6: "Вс",
}


def _parse_time_hhmm(value: str) -> time:
    parts = value.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Некорректный формат времени (ожидается HH:MM): {value}")
    hour = int(parts[0])
    minute = int(parts[1])
    return time(hour=hour, minute=minute)


@dataclass
class Meeting:
    name: str
    weekday_index: int
    time_of_day: time
    url: str
    timezone_key: str

    @property
    def weekday_label(self) -> str:
        return INDEX_TO_WEEKDAY_RU.get(self.weekday_index, str(self.weekday_index))

    @property
    def time_str(self) -> str:
        return f"{self.time_of_day.hour:02d}:{self.time_of_day.minute:02d}"


@dataclass
class AppConfig:
    telegram_token: str
    chat_ids: List[int]
    default_timezone_key: str
    meetings_file_path: str
    log_level: str
    owner_id: Optional[int]


def load_app_config() -> AppConfig:
    telegram_token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not telegram_token:
        raise RuntimeError("Переменная окружения TELEGRAM_BOT_TOKEN не задана")

    chat_ids_raw = os.getenv("CHAT_IDS", "").strip()
    if not chat_ids_raw:
        raise RuntimeError("Переменная окружения CHAT_IDS не задана. Укажите один или несколько chat_id через запятую.")
    chat_ids = [int(x.strip()) for x in chat_ids_raw.split(",") if x.strip()]

    default_timezone_key = os.getenv("DEFAULT_TIMEZONE", "Europe/Moscow")
    # Validate timezone early
    _ = ZoneInfo(default_timezone_key)

    meetings_file_path = os.getenv("MEETINGS_FILE", "src/meetings.yaml")
    log_level = os.getenv("LOG_LEVEL", "INFO")
    owner_id = os.getenv("OWNER_ID")
    owner_id_int = int(owner_id) if owner_id else None

    return AppConfig(
        telegram_token=telegram_token,
        chat_ids=chat_ids,
        default_timezone_key=default_timezone_key,
        meetings_file_path=meetings_file_path,
        log_level=log_level,
        owner_id=owner_id_int,
    )


def load_meetings(meetings_file_path: str, default_timezone_key: str) -> List[Meeting]:
    if not os.path.exists(meetings_file_path):
        return []

    with open(meetings_file_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    meetings_cfg = data.get("meetings", [])
    meetings: List[Meeting] = []
    for idx, raw in enumerate(meetings_cfg):
        try:
            name = str(raw["name"]).strip()
            weekday_key = str(raw["weekday"]).strip().lower()
            weekday_index = WEEKDAY_TO_INDEX.get(weekday_key)
            if weekday_index is None:
                raise ValueError(f"недопустимый день недели: {raw['weekday']}")

            time_of_day = _parse_time_hhmm(str(raw["time"]))
            url = str(raw["url"]).strip()
            timezone_key = str(raw.get("timezone") or default_timezone_key)
            # Validate tz
            _ = ZoneInfo(timezone_key)

            meetings.append(Meeting(
                name=name,
                weekday_index=weekday_index,
                time_of_day=time_of_day,
                url=url,
                timezone_key=timezone_key,
            ))
        except Exception as e:
            raise RuntimeError(f"Ошибка в конфигурации meetings[{idx}]: {e}")

    return meetings
