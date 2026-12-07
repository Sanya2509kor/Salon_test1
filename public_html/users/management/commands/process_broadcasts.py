# users/management/commands/process_broadcasts.py

import logging
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.db import transaction
from users.models import Broadcast
import pytz

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Обрабатывает запланированные рассылки'

    def add_arguments(self, parser):
        parser.add_argument(
            '--force',
            action='store_true',
            help='Принудительно отправить все рассылки со статусом pending'
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Показать что будет отправлено, но не отправлять'
        )
        parser.add_argument(
            '--minutes',
            type=int,
            default=5,
            help='Период проверки в минутах (по умолчанию: 5)'
        )
        parser.add_argument(
            '--timezone',
            type=str,
            default='Asia/Krasnoyarsk',
            help='Часовой пояс для проверки (по умолчанию: Asia/Krasnoyarsk)'
        )

    def handle(self, *args, **options):
        # Получаем текущее время в правильном часовом поясе
        now = timezone.now()
        
        # Если нужен другой часовой пояс
        tz_name = options.get('timezone', 'Asia/Krasnoyarsk')
        try:
            user_tz = pytz.timezone(tz_name)
            local_now = now.astimezone(user_tz)
        except:
            local_now = now
        
        force = options.get('force', False)
        dry_run = options.get('dry_run', False)
        minutes = options.get('minutes', 5)
        
        if dry_run:
            self.stdout.write(
                self.style.WARNING(
                    f'🔍 DRY RUN: Проверка рассылок для {local_now.strftime("%Y-%m-%d %H:%M")} '
                    f'(UTC: {now.strftime("%Y-%m-%d %H:%M")})'
                )
            )
        else:
            self.stdout.write(
                self.style.SUCCESS(
                    f'🔍 Проверка запланированных рассылок для {local_now.strftime("%Y-%m-%d %H:%M")} '
                    f'(UTC: {now.strftime("%Y-%m-%d %H:%M")})'
                )
            )
        
        # Находим рассылки для отправки
        if force:
            broadcasts = Broadcast.objects.filter(status='pending')
            self.stdout.write('  ⚡ Принудительная отправка всех pending рассылок')
        else:
            # Используем UTC время для фильтрации
            broadcasts = Broadcast.objects.filter(
                status='pending',
                send_at__lte=now,
                send_at__gte=now - timedelta(minutes=minutes)
            )
        
        count = broadcasts.count()
        
        if count == 0:
            self.stdout.write('  ✅ Нет запланированных рассылок')
            return
        
        self.stdout.write(f'  📨 Найдено рассылок для отправки: {count}')
        
        if dry_run:
            # Просто показываем, что будет отправлено
            for broadcast in broadcasts:
                self.stdout.write(
                    f'    📤 Будет отправлена: "{broadcast.title}" (ID: {broadcast.id})'
                )
                self.stdout.write(
                    f'       Получателей: {broadcast.get_recipients_count()}'
                )
                self.stdout.write(
                    f'       Запланировано: {broadcast.send_at.strftime("%d.%m.%Y %H:%M")}'
                )
                self.stdout.write(f'       Статус: {broadcast.get_status_display()}')
            return
        
        success_count = 0
        error_count = 0
        
        for broadcast in broadcasts:
            self.stdout.write(f'    📤 Отправка: "{broadcast.title}" (ID: {broadcast.id})')
            
            try:
                with transaction.atomic():
                    # Блокируем рассылку от повторной отправки
                    if broadcast.status == 'sending':
                        self.stdout.write(f'      ⏳ Рассылка уже отправляется, пропускаем')
                        continue
                    
                    # Проверяем, не была ли уже отправлена
                    refreshed = Broadcast.objects.get(id=broadcast.id)
                    if refreshed.status != 'pending':
                        self.stdout.write(f'      ⏳ Рассылка уже обработана, пропускаем')
                        continue
                    
                    # Отправляем рассылку
                    result = broadcast.send()
                    
                    if result:
                        success_count += 1
                        self.stdout.write(
                            self.style.SUCCESS(
                                f'      ✅ Завершено! Отправлено: {broadcast.sent_count}, '
                                f'Ошибок: {broadcast.failed_count}'
                            )
                        )
                    else:
                        error_count += 1
                        self.stdout.write(
                            self.style.ERROR(
                                f'      ❌ Ошибка отправки рассылки'
                            )
                        )
                        
            except Exception as e:
                error_count += 1
                self.stdout.write(
                    self.style.ERROR(f'      ❌ Критическая ошибка: {str(e)}')
                )
                logger.error(f'Ошибка отправки рассылки {broadcast.id}: {e}')
        
        # Итоговый отчет
        if not dry_run:
            self.stdout.write(
                self.style.SUCCESS(
                    f'\n📊 ИТОГО: Успешно: {success_count}, Ошибок: {error_count}'
                )
            )