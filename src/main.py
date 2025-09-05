import logging
from typing import List

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

from src.config import AppConfig, Meeting, load_app_config, load_meetings
from src.scheduler import schedule_meetings, clear_scheduled_meetings, _send_meeting_notification


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = (
        "Привет! Я бот-напоминалка о командных встречах.\n"
        "Команды:\n"
        "/meetings — посмотреть расписание встреч\n"
        "/add_meeting — добавить встречу\n"
        "/remove_meeting — удалить встречу\n"
        "/reload — перезагрузить конфигурацию встреч\n"
        "/chatid — показать ID этого чата\n"
        "/test — тестовая отправка"
    )
    await update.message.reply_text(message)


async def cmd_meetings(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    meetings: List[Meeting] = context.application.bot_data["meetings"]
    if not meetings:
        await update.message.reply_text("Встречи не настроены.")
        return

    lines: List[str] = ["Настроенные встречи:"]
    for m in meetings:
        lines.append(f"• {m.name}: {m.weekday_label} в {m.time_str} — {m.url} ({m.timezone_key})")
    await update.message.reply_text("\n".join(lines), disable_web_page_preview=True)


async def cmd_reload(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Перезагрузка конфигурации (только для владельца, если задан OWNER_ID)."""
    owner_id = context.application.bot_data.get("owner_id")
    if owner_id is not None and update.effective_user and update.effective_user.id != owner_id:
        await update.message.reply_text("Эта команда доступна только владельцу бота.")
        return

    app_config: AppConfig = context.application.bot_data["app_config"]
    new_meetings = load_meetings(app_config.meetings_file_path, app_config.default_timezone_key)
    context.application.bot_data["meetings"] = new_meetings

    # Перепланировать задачи
    clear_scheduled_meetings(context.application.job_queue)
    schedule_meetings(context.application, context.application.job_queue, app_config, new_meetings)

    await update.message.reply_text("Конфигурация встреч перезагружена и расписание обновлено.")


async def cmd_force_reload(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Принудительная перезагрузка конфигурации для всех пользователей."""
    app_config: AppConfig = context.application.bot_data["app_config"]
    new_meetings = load_meetings(app_config.meetings_file_path, app_config.default_timezone_key)
    context.application.bot_data["meetings"] = new_meetings

    # Перепланировать задачи
    clear_scheduled_meetings(context.application.job_queue)
    schedule_meetings(context.application, context.application.job_queue, app_config, new_meetings)

    # Отладочная информация
    meetings_info = []
    for m in new_meetings:
        meetings_info.append(f"• {m.name}: {m.weekday_label} в {m.time_str}")
    
    message = f"Конфигурация перезагружена. Загружено встреч: {len(new_meetings)}\n" + "\n".join(meetings_info)
    await update.message.reply_text(message)


async def cmd_chatid(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    chat_type = update.effective_chat.type
    await update.message.reply_text(f"ID этого чата: {chat_id}\nТип: {chat_type}")


async def cmd_test(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Тестовая отправка сообщения в канал."""
    app_config: AppConfig = context.application.bot_data["app_config"]
    for chat_id in app_config.chat_ids:
        try:
            await context.bot.send_message(
                chat_id=chat_id, 
                text="🧪 Тестовое сообщение от бота-напоминалки"
            )
        except Exception as e:
            await update.message.reply_text(f"Ошибка отправки в {chat_id}: {e}")
    
    await update.message.reply_text("Тестовые сообщения отправлены во все чаты из CHAT_IDS")


async def cmd_jobs(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Показать запланированные задачи."""
    jobs = list(context.application.job_queue.jobs())
    if not jobs:
        await update.message.reply_text("Нет запланированных задач.")
        return
    
    message = f"Запланировано задач: {len(jobs)}\n\n"
    for job in jobs:
        if job.name and job.name.startswith("meeting:"):
            message += f"• {job.name}\n"
            if hasattr(job, 'next_run_time') and job.next_run_time:
                message += f"  Следующий запуск: {job.next_run_time}\n"
    
    await update.message.reply_text(message)


async def cmd_add_meeting(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Добавить встречу через бота."""
    if not context.args or len(context.args) < 4:
        message = (
            "Использование: /add_meeting <название> <день> <время> <ссылка>\n"
            "Пример: /add_meeting \"Еженедельный синк\" пт 18:00 https://t.me/+link\n"
            "Дни: пн, вт, ср, чт, пт, сб, вс\n"
            "Время в формате HH:MM (московское время)\n\n"
            "Для разовой встречи: /add_meeting_once <название> <дата> <время> <ссылка>\n"
            "Пример: /add_meeting_once \"Важная встреча\" 2025-09-06 18:00 https://t.me/+link"
        )
        await update.message.reply_text(message)
        return
    
    try:
        name = context.args[0].strip('"')
        weekday = context.args[1].lower()
        time_str = context.args[2]
        url = context.args[3]
        
        # Создаем новую встречу
        from src.config import Meeting, WEEKDAY_TO_INDEX, _parse_time_hhmm
        from datetime import time
        
        weekday_index = WEEKDAY_TO_INDEX.get(weekday)
        if weekday_index is None:
            await update.message.reply_text(f"Недопустимый день недели: {weekday}")
            return
        
        time_obj = _parse_time_hhmm(time_str)
        
        new_meeting = Meeting(
            name=name,
            weekday_index=weekday_index,
            time_of_day=time_obj,
            url=url,
            timezone_key="Europe/Moscow"
        )
        
        # Добавляем к существующим встречам
        meetings: List[Meeting] = context.application.bot_data["meetings"]
        meetings.append(new_meeting)
        context.application.bot_data["meetings"] = meetings
        
        # Перепланируем
        app_config: AppConfig = context.application.bot_data["app_config"]
        clear_scheduled_meetings(context.application.job_queue)
        schedule_meetings(context.application, context.application.job_queue, app_config, meetings)
        
        await update.message.reply_text(f"Встреча '{name}' добавлена на {weekday} в {time_str}")
        
    except Exception as e:
        await update.message.reply_text(f"Ошибка: {e}")


async def cmd_remove_meeting(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Удалить встречу через бота."""
    if not context.args:
        meetings: List[Meeting] = context.application.bot_data["meetings"]
        if not meetings:
            await update.message.reply_text("Нет встреч для удаления.")
            return
        
        message = "Доступные встречи:\n"
        for i, meeting in enumerate(meetings):
            message += f"{i+1}. {meeting.name} ({meeting.weekday_label} в {meeting.time_str})\n"
        message += "\nИспользование: /remove_meeting <номер>"
        await update.message.reply_text(message)
        return
    
    try:
        index = int(context.args[0]) - 1
        meetings: List[Meeting] = context.application.bot_data["meetings"]
        
        if index < 0 or index >= len(meetings):
            await update.message.reply_text("Неверный номер встречи.")
            return
        
        removed_meeting = meetings.pop(index)
        context.application.bot_data["meetings"] = meetings
        
        # Перепланируем
        app_config: AppConfig = context.application.bot_data["app_config"]
        clear_scheduled_meetings(context.application.job_queue)
        schedule_meetings(context.application, context.application.job_queue, app_config, meetings)
        
        await update.message.reply_text(f"Встреча '{removed_meeting.name}' удалена.")
        
    except ValueError:
        await update.message.reply_text("Номер должен быть числом.")
    except Exception as e:
        await update.message.reply_text(f"Ошибка: {e}")


async def cmd_add_meeting_once(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Добавить разовую встречу на конкретную дату."""
    if not context.args or len(context.args) < 4:
        message = (
            "Использование: /add_meeting_once <название> <дата> <время> <ссылка>\n"
            "Пример: /add_meeting_once \"Важная встреча\" 2025-09-06 18:00 https://t.me/+link\n"
            "Дата в формате YYYY-MM-DD\n"
            "Время в формате HH:MM (московское время)"
        )
        await update.message.reply_text(message)
        return
    
    try:
        name = context.args[0].strip('"')
        date_str = context.args[1]
        time_str = context.args[2]
        url = context.args[3]
        
        from datetime import datetime, date
        from src.config import _parse_time_hhmm
        from zoneinfo import ZoneInfo
        
        # Парсим дату и время
        meeting_date = datetime.strptime(date_str, "%Y-%m-%d").date()
        time_obj = _parse_time_hhmm(time_str)
        
        # Создаем datetime в московском времени
        meeting_tz = ZoneInfo("Europe/Moscow")
        utc_tz = ZoneInfo("UTC")
        
        meeting_datetime = datetime.combine(meeting_date, time_obj)
        meeting_datetime = meeting_datetime.replace(tzinfo=meeting_tz)
        
        # Конвертируем в UTC
        utc_datetime = meeting_datetime.astimezone(utc_tz)
        
        # Планируем разовую задачу
        app_config: AppConfig = context.application.bot_data["app_config"]
        for chat_id in app_config.chat_ids:
            job_name = f"once:{chat_id}:{name}:{date_str}:{time_str}"
            
            # Создаем разовую задачу
            context.application.job_queue.run_once(
                _send_meeting_notification,
                when=utc_datetime,
                name=job_name,
                data={"meeting": type('Meeting', (), {
                    'name': name,
                    'weekday_label': meeting_date.strftime('%A'),
                    'time_str': time_str,
                    'url': url,
                    'timezone_key': 'Europe/Moscow'
                })(), "chat_id": chat_id},
            )
        
        await update.message.reply_text(f"Разовая встреча '{name}' запланирована на {date_str} в {time_str}")
        
    except ValueError as e:
        await update.message.reply_text(f"Ошибка формата: {e}")
    except Exception as e:
        await update.message.reply_text(f"Ошибка: {e}")


def build_application() -> "Application":
    load_dotenv()

    app_config = load_app_config()

    logging.basicConfig(
        level=getattr(logging, app_config.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    application = ApplicationBuilder().token(app_config.telegram_token).build()

    # Сохраняем конфиг и встречи в bot_data
    application.bot_data["app_config"] = app_config
    application.bot_data["meetings"] = load_meetings(app_config.meetings_file_path, app_config.default_timezone_key)
    application.bot_data["owner_id"] = app_config.owner_id

    # Команды
    application.add_handler(CommandHandler("start", cmd_start))
    application.add_handler(CommandHandler("help", cmd_start))
    application.add_handler(CommandHandler("meetings", cmd_meetings))
    application.add_handler(CommandHandler("add_meeting", cmd_add_meeting))
    application.add_handler(CommandHandler("add_meeting_once", cmd_add_meeting_once))
    application.add_handler(CommandHandler("remove_meeting", cmd_remove_meeting))
    application.add_handler(CommandHandler("reload", cmd_reload))
    application.add_handler(CommandHandler("force_reload", cmd_force_reload))
    application.add_handler(CommandHandler("chatid", cmd_chatid))
    application.add_handler(CommandHandler("test", cmd_test))
    application.add_handler(CommandHandler("jobs", cmd_jobs))

    # Планируем напоминания (если JobQueue доступен)
    try:
        schedule_meetings(application, application.job_queue, app_config, application.bot_data["meetings"])
    except Exception as e:
        print(f"Не удалось настроить расписание: {e}")
        print("Бот будет работать без автоматических напоминаний.")

    return application


async def reset_webhook(token: str) -> None:
    """Сброс webhook перед запуском polling"""
    import aiohttp
    async with aiohttp.ClientSession() as session:
        async with session.post(f"https://api.telegram.org/bot{token}/deleteWebhook") as response:
            result = await response.json()
            print(f"Webhook reset result: {result}")

def main() -> None:
    application = build_application()
    application.run_polling(
        allowed_updates=Update.ALL_TYPES, 
        drop_pending_updates=True
    )


if __name__ == "__main__":
    main()
