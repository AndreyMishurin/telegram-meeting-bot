from __future__ import annotations

from datetime import time
from typing import List

from telegram.ext import Application, CallbackContext
from zoneinfo import ZoneInfo

from src.config import AppConfig, Meeting


def _build_message(meeting: Meeting) -> str:
    return (
        f"⏰ Напоминание о встрече: {meeting.name}\n"
        f"🔗 Ссылка: {meeting.url}\n"
        f"{meeting.weekday_label} в {meeting.time_str} ({meeting.timezone_key})"
    )


async def _send_meeting_notification(context: CallbackContext) -> None:
    meeting: Meeting = context.job.data["meeting"]
    chat_id: int = context.job.data["chat_id"]
    message = _build_message(meeting)
    await context.bot.send_message(chat_id=chat_id, text=message, disable_web_page_preview=True)


def clear_scheduled_meetings(job_queue) -> None:
    for job in list(job_queue.jobs()):
        if job.name and job.name.startswith("meeting:"):
            job.schedule_removal()


def schedule_meetings(application: Application, job_queue, app_config: AppConfig, meetings: List[Meeting]) -> None:
    if job_queue is None:
        print("JobQueue не инициализирован. Напоминания не будут работать.")
        return
        
    clear_scheduled_meetings(job_queue)

    for meeting in meetings:
        # Конвертируем московское время в UTC для планировщика
        from datetime import datetime, date
        meeting_tz = ZoneInfo(meeting.timezone_key)
        utc_tz = ZoneInfo("UTC")
        
        # Создаем datetime в московском времени
        today = date.today()
        meeting_datetime = datetime.combine(today, meeting.time_of_day)
        meeting_datetime = meeting_datetime.replace(tzinfo=meeting_tz)
        
        # Конвертируем в UTC
        utc_datetime = meeting_datetime.astimezone(utc_tz)
        utc_time = utc_datetime.time()
        
        # Если время уже прошло сегодня, планируем на следующий день
        now_utc = datetime.now(utc_tz)
        if utc_time < now_utc.time():
            print(f"Время {utc_time} UTC уже прошло, планируем на завтра")
        
        for chat_id in app_config.chat_ids:
            job_name = f"meeting:{chat_id}:{meeting.name}:{meeting.weekday_index}:{meeting.time_str}"
            print(f"Планируем задачу: {job_name} на время {utc_time} UTC (московское время: {meeting.time_str})")
            job_queue.run_daily(
                _send_meeting_notification,
                time=utc_time,
                days=(meeting.weekday_index,),
                name=job_name,
                data={"meeting": meeting, "chat_id": chat_id},
            )
