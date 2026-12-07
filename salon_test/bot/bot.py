# bot/bot.py

import requests
import logging
from django.conf import settings
from threading import Thread

logger = logging.getLogger(__name__)


class UserTelegramNotifier:
    def __init__(self):
        self.bot_token = getattr(settings, 'TELEGRAM_NOTIFICATION_BOT_TOKEN', None)
        
        # 👇 ИСПОЛЬЗУЕМ CLOUDFLARE WORKER
        self.worker_url = "https://autumn-band-ae30.korchemkins0.workers.dev"
        self.base_url = f"{self.worker_url}/bot{self.bot_token}" if self.bot_token else None
    
    def send_message(self, chat_id, message, parse_mode='HTML'):
        if not self.bot_token or not self.base_url:
            logger.warning("Telegram notification bot token not configured")
            return False
        
        if not chat_id:
            logger.warning("Chat ID is empty")
            return False
        
        url = f"{self.base_url}/sendMessage"
        payload = {
            'chat_id': chat_id,
            'text': message,
            'parse_mode': parse_mode
        }
        
        try:
            response = requests.post(url, json=payload, timeout=10)
            if response.status_code == 200:
                logger.info(f"Telegram message sent to {chat_id}")
                return True
            else:
                logger.error(f"Telegram API error: {response.status_code} - {response.text}")
                return False
        except requests.RequestException as e:
            logger.error(f"Error sending Telegram message: {e}")
            return False
    
    def send_user_appointment_notification(self, appointment, notification_type='reminder'):
        user = appointment.user
        if not user:
            logger.warning(f"Appointment {appointment.id} has no user")
            return False
        
        if not user.telegram_notifications_enabled:
            logger.info(f"User {user.id} has notifications disabled")
            return False
        
        if not user.telegram_chat_id:
            logger.info(f"User {user.id} has no chat_id")
            return False
        
        message = self._format_user_appointment_message(appointment, notification_type)
        return self.send_message(user.telegram_chat_id, message)
    
    def _format_user_appointment_message(self, appointment, notification_type='reminder'):
        user = appointment.user
        
        titles = {
            'reminder': '⏰ Напоминание о записи!',
            'morning': '🌅 Доброе утро! Сегодня у вас запись!',
            'new': '✅ Вы успешно записаны!',
            'cancelled': '❌ Запись отменена!',
            'rescheduled': '🔄 Время записи изменено!'
        }
        title = titles.get(notification_type, '📅 Информация о записи')
        
        message = f"""
<b>{title}</b>

━━━━━━━━━━━━━━━━━━━━
👤 <b>Клиент:</b> {user.first_name or user.username}
📋 <b>Услуга:</b> {appointment.product.name if appointment.product else 'Не указана'}
📆 <b>Дата:</b> {appointment.date.date.strftime('%d.%m.%Y')}
⏰ <b>Время:</b> {appointment.time.time.strftime('%H:%M')}
"""
        
        if hasattr(appointment, 'colors') and appointment.colors.exists():
            color_names = [color.name for color in appointment.colors.all()]
            message += f"🎨 <b>Цвета:</b> {', '.join(color_names)}\n"
        
        if appointment.comment:
            message += f"💬 <b>Комментарий:</b> {appointment.comment[:100]}\n"
        
        message += """
━━━━━━━━━━━━━━━━━━━━
📍 <b>Адрес:</b> г. Красноярск, ул. Примерная, 123
📞 <b>Телефон:</b> +7 (999) 123-45-67
<b>Телеграм:</b> @I_L0ve_y0u_baby
"""
        if notification_type == 'reminder':
            message += """
<i>Не забудьте взять с собой хорошее настроение!</i>
"""
        
        return message.strip()
    
    def send_broadcast(self, users, message):
        sent_count = 0
        failed_count = 0
        
        for user in users:
            if not user.telegram_chat_id:
                failed_count += 1
                continue
            
            user_message = f"""
👋 Здравствуйте, {user.first_name or user.username}!

{message}
            """
            
            result = self.send_message(user.telegram_chat_id, user_message)
            
            if result:
                sent_count += 1
            else:
                failed_count += 1
        
        return sent_count, failed_count


user_notifier = UserTelegramNotifier()


def send_telegram_notification(chat_id, message):
    return user_notifier.send_message(chat_id, message)


def send_user_appointment_notification(appointment, notification_type='reminder'):
    return user_notifier.send_user_appointment_notification(appointment, notification_type)


def send_broadcast_to_users(users, message):
    return user_notifier.send_broadcast(users, message)


def send_telegram_async(chat_id, message):
    Thread(target=user_notifier.send_message, args=(chat_id, message), daemon=True).start()