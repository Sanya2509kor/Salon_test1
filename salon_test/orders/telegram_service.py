# orders/telegram_service.py

import requests
from django.conf import settings
from django.urls import reverse
from threading import Thread
from django.utils import timezone


class TelegramNotifier:
    def __init__(self):
        # Используем правильные переменные из settings
        self.bot_token = getattr(settings, 'TELEGRAM_BOT_TOKEN', None)
        self.chat_id = getattr(settings, 'TELEGRAM_CHAT_ID', None)
        
        # 👇 ИСПОЛЬЗУЕМ CLOUDFLARE WORKER (если включён)
        # Если хотите использовать Worker — раскомментируйте строку ниже
        # и закомментируйте строку с api.telegram.org
        self.worker_url = getattr(settings, 'TELEGRAM_WORKER_URL', None)
        
        if self.worker_url:
            # Используем Cloudflare Worker
            self.base_url = f"{self.worker_url}/bot{self.bot_token}" if self.bot_token else None
        else:
            # Используем прямой API (по умолчанию)
            self.base_url = f"https://api.telegram.org/bot{self.bot_token}" if self.bot_token else None
    
    def send_message(self, message):
        """Отправляет сообщение в Telegram"""
        if not self.bot_token or not self.chat_id or not self.base_url:
            print(f"❌ Telegram credentials not set: token={bool(self.bot_token)}, chat_id={bool(self.chat_id)}")
            return False
            
        url = f"{self.base_url}/sendMessage"
        payload = {
            'chat_id': self.chat_id,
            'text': message,
            'parse_mode': 'HTML'
        }
        
        try:
            response = requests.post(url, json=payload, timeout=20)
            if response.status_code == 200:
                print("✅ Telegram message sent successfully")
                return True
            else:
                print(f"❌ Telegram API error: {response.status_code} - {response.text}")
                return False
        except Exception as e:
            print(f"❌ Error sending Telegram message: {e}")
            return False
    
    def send_appointment_notification(self, appointment):
        """Отправляет уведомление о новой записи"""
        message = self._format_appointment_message(appointment)
        return self.send_message(message)
    
    def send_appointment_cancellation_notification(self, appointment):
        """Отправляет уведомление об отмене записи"""
        message = self._format_cancellation_message(appointment)
        return self.send_message(message)
    
    def _format_appointment_message(self, appointment):
        """Форматирует сообщение о новой записи"""
        # Получаем URL для админки (если нужно)
        admin_url = getattr(settings, 'SITE_URL', '')
        
        # Формируем список цветов
        colors_text = ""
        if hasattr(appointment, 'colors') and appointment.colors.exists():
            color_names = [color.name for color in appointment.colors.all()]
            colors_text = f"\n🎨 <b>Цвета:</b> {', '.join(color_names)}"
        
        # Формируем комментарий
        comment_text = ""
        if appointment.comment:
            comment_text = f"\n💬 <b>Комментарий:</b> {appointment.comment}"
        
        # Информация о пользователе (если авторизован)
        user_info = ""
        if appointment.user:
            user_info = f"\n👤 <b>Пользователь:</b> @{appointment.user.username} (ID: {appointment.user.id})"
            if hasattr(appointment.user, 'telegram_notifications_enabled'):
                if appointment.user.telegram_notifications_enabled and appointment.user.telegram_chat_id:
                    user_info += f"\n📱 <b>Telegram:</b> ✅ (уведомления включены)"
                else:
                    user_info += f"\n📱 <b>Telegram:</b> ❌ (не подключен)"
        else:
            user_info = "\n👤 <b>Пользователь:</b> Не авторизован"
        
        message = f"""
🔔 <b>НОВАЯ ЗАПИСЬ!</b> 🔔

━━━━━━━━
👤 <b>Клиент:</b> {appointment.name}
📞 <b>Телефон:</b> {appointment.phone}
📅 <b>Дата:</b> {appointment.date.date.strftime('%d.%m.%Y')}
⏰ <b>Время:</b> {appointment.time.time.strftime('%H:%M')}
💇 <b>Услуга:</b> {appointment.product.name}{colors_text}{comment_text}{user_info}
━━━━━━━━

🆔 <b>ID записи:</b> {appointment.id}
📅 <b>Создана:</b> {appointment.created_at.strftime('%d.%m.%Y %H:%M')}
        """.strip()
        
        # Добавляем ссылку на админку, если есть
        if admin_url:
            try:
                admin_link = f"{admin_url}{reverse('admin:orders_appointment_change', args=[appointment.id])}"
                message += f"\n\n🔗 <a href='{admin_link}'>Посмотреть в админке</a>"
            except:
                pass
        
        return message

    def _format_cancellation_message(self, appointment):
        """Форматирует сообщение об отмене записи"""
        message = f"""
❌ <b>ЗАПИСЬ ОТМЕНЕНА!</b> ❌

━━━━━━━━━━━━━━━━━━━━
👤 <b>Клиент:</b> {appointment.name}
📞 <b>Телефон:</b> {appointment.phone}
📅 <b>Дата:</b> {appointment.date.date.strftime('%d.%m.%Y')}
⏰ <b>Время:</b> {appointment.time.time.strftime('%H:%M')}
💇 <b>Услуга:</b> {appointment.product.name}
━━━━━━━━━━━━━━━━━━━━

🆔 <b>ID записи:</b> {appointment.id}
        """.strip()
        
        return message

    def send_reminder_2h(self, appointment):
        """Отправляет напоминание за 2 часа до записи"""
        message = f"""
⏰ <b>НАПОМИНАНИЕ! ЧЕРЕЗ 2 ЧАСА ЗАПИСЬ</b> ⏰

━━━━━━
👤 <b>Клиент:</b> {appointment.name}
📞 <b>Телефон:</b> {appointment.phone}
📅 <b>Дата:</b> {appointment.date.date.strftime('%d.%m.%Y')}
⏰ <b>Время:</b> {appointment.time.time.strftime('%H:%M')}
💇 <b>Услуга:</b> {appointment.product.name}
━━━━━━
        """
        return self.send_message(message)

    def send_day_reminder_bulk_detailed(self, appointments):
        """Отправляет детальное сообщение со всеми записями (ОДНО сообщение)"""
        if not appointments:
            message = f"""
📅 <b>РАСПИСАНИЕ НА {timezone.now().strftime('%d.%m.%Y')}</b>

━━━━━━━
✅ <b>На сегодня записей нет</b>
😊 <b>Хорошего дня!</b>
            """.strip()
            return self.send_message(message)
        
        # Сортируем по времени
        appointments = sorted(appointments, key=lambda x: x.time.time)
        
        # Формируем таблицу записей
        rows = []
        for apt in appointments:
            time_str = apt.time.time.strftime('%H:%M')
            rows.append(
                f"┌─ <b>{time_str}</b>\n"
                f"├ 👤 {apt.name}\n"
                f"├ 📞 {apt.phone or 'Не указан'}\n"
                f"├ 💇 {apt.product.name}\n"
                f"└─ ═══════"
            )
        
        message = f"""
📅 <b>ПЛАН РАБОТ НА СЕГОДНЯ</b>
<b>{timezone.now().strftime('%d.%m.%Y')}</b>

━━━━━━━
<b>👥 Всего клиентов: {len(appointments)}</b>
━━━━━━━

{chr(10).join(rows)}

<b>🎯 Хорошего рабочего дня!</b>
        """.strip()
        
        return self.send_message(message)


def send_telegram_async(notifier, appointment, notification_type='appointment'):
    """
    Асинхронная отправка уведомления
    
    Args:
        notifier: экземпляр TelegramNotifier
        appointment: объект Appointment
        notification_type: тип уведомления ('appointment' или 'cancellation')
    """
    if notification_type == 'cancellation':
        Thread(target=notifier.send_appointment_cancellation_notification, args=(appointment,)).start()
    else:
        Thread(target=notifier.send_appointment_notification, args=(appointment,)).start()