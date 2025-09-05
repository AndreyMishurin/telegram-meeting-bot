# Telegram Meeting Reminder Bot

Бот для напоминаний о командных встречах и отправки ссылок в нужный день и время. Реализован на `python-telegram-bot` с использованием `JobQueue` для расписания.

## ✨ Возможности

- 📅 **Еженедельные встречи** — автоматические напоминания каждый день недели
- 🎯 **Разовые встречи** — напоминания на конкретную дату
- ⏰ **Правильная работа с таймзонами** — московское время автоматически конвертируется в UTC
- 💬 **Управление через команды** — добавление/удаление встреч прямо в Telegram
- 🔄 **Горячая перезагрузка** — обновление расписания без перезапуска бота

## 🚀 Быстрый старт

### 1. Установка

```bash
git clone <ваш-репозиторий>
cd telegram-meeting-bot
python3 -m venv .venv
source .venv/bin/activate  # Linux/Mac
# или .venv\Scripts\activate  # Windows
pip install -r requirements.txt
```

### 2. Настройка

Создайте файл `.env`:

```dotenv
TELEGRAM_BOT_TOKEN=ВАШ_ТОКЕН_БОТА
CHAT_IDS=123456789,-987654321
DEFAULT_TIMEZONE=Europe/Moscow
MEETINGS_FILE=src/meetings.yaml
LOG_LEVEL=INFO
OWNER_ID=ваш_telegram_user_id_необязательно
```

**Как получить:**
- **TELEGRAM_BOT_TOKEN**: создайте бота через `@BotFather`
- **CHAT_IDS**: напишите боту `/chatid` в нужном чате/канале
- **OWNER_ID**: напишите `@userinfobot` → Start

### 3. Запуск

```bash
python run.py
```

## 📋 Команды бота

| Команда | Описание | Пример |
|---------|----------|---------|
| `/start` | Справка по командам | `/start` |
| `/meetings` | Показать все встречи | `/meetings` |
| `/add_meeting` | Добавить еженедельную встречу | `/add_meeting "Синк" пт 18:00 https://t.me/+link` |
| `/add_meeting_once` | Добавить разовую встречу | `/add_meeting_once "Демо" 2025-09-06 15:00 https://t.me/+link` |
| `/remove_meeting` | Удалить встречу | `/remove_meeting 1` |
| `/jobs` | Показать запланированные задачи | `/jobs` |
| `/test` | Тестовая отправка в канал | `/test` |
| `/chatid` | Показать ID текущего чата | `/chatid` |
| `/reload` | Перезагрузить конфигурацию (только OWNER_ID) | `/reload` |

## ⚙️ Настройка встреч

### Еженедельные встречи
```
/add_meeting "Название" день время ссылка
```

**Дни недели:** `пн`, `вт`, `ср`, `чт`, `пт`, `сб`, `вс`  
**Время:** `HH:MM` (московское время)

**Пример:**
```
/add_meeting "Еженедельный синк" пт 18:00 https://alfabank.ktalk.ru/ytac8lahtv44
```

### Разовые встречи
```
/add_meeting_once "Название" дата время ссылка
```

**Дата:** `YYYY-MM-DD`  
**Время:** `HH:MM` (московское время)

**Пример:**
```
/add_meeting_once "Важная встреча" 2025-09-06 15:00 https://t.me/+link
```

## 🏗️ Архитектура

```
src/
├── main.py          # Основной файл бота
├── config.py        # Конфигурация и парсинг встреч
├── scheduler.py     # Планировщик задач
└── meetings.yaml    # Файл с встречами (опционально)
```

## 🔧 Продакшн

### Systemd сервис
```ini
[Unit]
Description=Telegram Meeting Bot
After=network.target

[Service]
Type=simple
User=your-user
WorkingDirectory=/path/to/bot
ExecStart=/path/to/bot/.venv/bin/python run.py
Restart=always

[Install]
WantedBy=multi-user.target
```

### Docker
```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["python", "run.py"]
```

## 📝 Логи

Логи выводятся в консоль. Уровень логирования настраивается через `LOG_LEVEL` в `.env`:
- `DEBUG` — подробные логи
- `INFO` — основные события (по умолчанию)
- `WARNING` — предупреждения
- `ERROR` — только ошибки

## 🐛 Решение проблем

**Бот не отправляет уведомления:**
1. Проверьте права бота в канале (должен быть администратором)
2. Убедитесь, что `CHAT_IDS` указаны правильно
3. Проверьте команду `/jobs` — есть ли запланированные задачи
4. Посмотрите логи в консоли

**Ошибка "Conflict: terminated by other getUpdates request":**
- Остановите все экземпляры бота
- Подождите 30 секунд
- Запустите заново

**Время работает неправильно:**
- Время в командах указывается по московскому времени
- Бот автоматически конвертирует в UTC для планировщика

## 📄 Лицензия

MIT License
