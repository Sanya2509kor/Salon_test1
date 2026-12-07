# users/management/commands/check_notifications.py

import logging
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from bot.bot import send_user_appointment_notification  # ← ИЗМЕНЕНО
from orders.models import Appointment

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Проверяет и отправляет уведомления для текущей минуты'

    def handle(self, *args, **options):
        now_utc = timezone.now()
        now = timezone.localtime(now_utc)
        
        self.stdout.write(f'🔍 Проверка уведомлений для {now.strftime("%Y-%m-%d %H:%M")}')
        
        sent_count = 0
        
        # 1. Проверяем записи, которые будут через 2 часа
        appointment_time = now + timedelta(hours=2)
        
        appointments = Appointment.objects.filter(
            date__date=appointment_time.date(),
            time__time__hour=appointment_time.hour,
            time__time__minute=appointment_time.minute,
            status='confirmed',
            reminder_2h_sent=False,
        ).select_related('user', 'product', 'date', 'time')
        
        for appointment in appointments:
            if send_user_appointment_notification(appointment, 'reminder'):
                appointment.reminder_2h_sent = True
                appointment.save(update_fields=['reminder_2h_sent'])
                sent_count += 1
                self.stdout.write(f'  ✅ Отправлено напоминание за 2 часа для записи #{appointment.id}')
        
        # 2. Утренние уведомления в 9:00
        if now.hour == 9 and now.minute == 0:
            today = now.date()
            today_appointments = Appointment.objects.filter(
                date__date=today,
                status='confirmed',
                day_reminder_sent=False,
            ).select_related('user', 'product', 'date', 'time')
            
            for appointment in today_appointments:
                if send_user_appointment_notification(appointment, 'morning'):
                    appointment.day_reminder_sent = True
                    appointment.save(update_fields=['day_reminder_sent'])
                    sent_count += 1
                    self.stdout.write(f'  ✅ Отправлено утреннее уведомление для записи #{appointment.id}')
        
        if sent_count == 0:
            self.stdout.write('  ✅ Нет уведомлений для отправки')
        else:
            self.stdout.write(self.style.SUCCESS(f'✅ Всего отправлено: {sent_count} уведомлений'))