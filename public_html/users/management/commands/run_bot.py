# users/management/commands/run_bot.py

import logging
import time
import requests
from django.core.management.base import BaseCommand
from django.conf import settings
from django.db import connection
from users.models import User
from orders.models import Appointment

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Запускает Telegram бота (polling режим)'

    def handle(self, *args, **options):
        bot_token = getattr(settings, 'TELEGRAM_NOTIFICATION_BOT_TOKEN', None)
        
        if not bot_token:
            self.stderr.write(self.style.ERROR('❌ TELEGRAM_NOTIFICATION_BOT_TOKEN не настроен в .env'))
            return
        
        self.stdout.write(self.style.SUCCESS('🚀 Запуск Telegram бота...'))
        self.stdout.write(f'📌 Токен: {bot_token[:15]}...')
        self.stdout.write('🔄 Бот запущен в режиме polling')
        self.stdout.write('✅ Ожидание сообщений...\n')
        
        try:
            self._run_polling(bot_token)
        except KeyboardInterrupt:
            self.stdout.write(self.style.WARNING('\n⏹️ Бот остановлен'))
        except Exception as e:
            self.stderr.write(self.style.ERROR(f'❌ Ошибка: {e}'))
            raise
    
    def _run_polling(self, bot_token):
        """Запускает polling для получения обновлений"""
        worker_url = "https://autumn-band-ae30.korchemkins0.workers.dev"
        base_url = f"{worker_url}/bot{bot_token}"
        
        offset = 0
        
        while True:
            try:
                url = f"{base_url}/getUpdates"
                params = {
                    'offset': offset,
                    'timeout': 25,  # 👈 УМЕНЬШИЛИ с 30 до 25
                    'allowed_updates': ['message']
                }
                
                # 👇 УВЕЛИЧИЛИ ТАЙМАУТ ДО 60 СЕКУНД
                response = requests.get(url, params=params, timeout=60)
                data = response.json()
                
                if not data.get('ok'):
                    logger.error(f"Ошибка API: {data}")
                    time.sleep(5)
                    continue
                
                updates = data.get('result', [])
                
                for update in updates:
                    offset = update['update_id'] + 1
                    
                    if 'message' in update:
                        message = update['message']
                        chat_id = message['chat']['id']
                        text = message.get('text', '')
                        user = message.get('from', {})
                        first_name = user.get('first_name', 'Пользователь')
                        username = user.get('username', '')
                        
                        if text == '/start':
                            self._handle_start(chat_id, first_name, username)
                        elif text == '/help':
                            self._handle_help(chat_id)
                        elif text == '/status':
                            self._handle_status(chat_id)
                        else:
                            self._handle_unknown(chat_id)
                
                time.sleep(1)
                
            except requests.Timeout:
                logger.warning("⚠️ Таймаут при получении обновлений, перезапуск...")
                time.sleep(2)
                continue
            except requests.RequestException as e:
                logger.error(f"Ошибка соединения: {e}")
                time.sleep(5)
            except Exception as e:
                logger.error(f"Ошибка: {e}")
                time.sleep(5)
    
    def _send_message(self, chat_id, message):
        """Отправляет сообщение в Telegram через Worker"""
        bot_token = getattr(settings, 'TELEGRAM_NOTIFICATION_BOT_TOKEN', None)
        if not bot_token:
            return
        
        worker_url = "https://autumn-band-ae30.korchemkins0.workers.dev"
        url = f"{worker_url}/bot{bot_token}/sendMessage"
        payload = {
            'chat_id': chat_id,
            'text': message,
            'parse_mode': 'HTML'
        }
        
        try:
            requests.post(url, json=payload, timeout=15)
        except Exception as e:
            logger.error(f"Ошибка отправки: {e}")
    
    def _handle_start(self, chat_id, first_name, username):
        """Обработчик команды /start"""
        try:
            connection.close()
            chat_id_str = str(chat_id)
            
            user = User.objects.filter(telegram_chat_id=chat_id_str).first()
            
            if user:
                user.telegram_notifications_enabled = True
                user.save(update_fields=['telegram_notifications_enabled'])
                
                message = f"""
👋 Здравствуйте, {user.first_name or 'пользователь'}!

✅ Ваш Chat ID уже привязан к аккаунту: <code>{chat_id}</code>

🔔 Уведомления о записях <b>включены</b>!

📊 <b>Ваша статистика:</b>
📝 Активных записей: {Appointment.objects.filter(user=user, status='confirmed').count()}

💡 Чтобы отключить уведомления - зайдите в профиль на сайте.
                """
            else:
                user_by_username = None
                if username:
                    user_by_username = User.objects.filter(username=username).first()
                
                if user_by_username:
                    user_by_username.telegram_chat_id = chat_id_str
                    user_by_username.telegram_notifications_enabled = True
                    user_by_username.save(update_fields=['telegram_chat_id', 'telegram_notifications_enabled'])
                    
                    message = f"""
👋 Здравствуйте, {user_by_username.first_name or 'пользователь'}!

✅ Ваш Chat ID успешно привязан: <code>{chat_id}</code>

🔔 Уведомления о записях <b>включены</b>!

📊 <b>Ваша статистика:</b>
📝 Активных записей: {Appointment.objects.filter(user=user_by_username, status='confirmed').count()}
                    """
                else:
                    message = f"""
👋 Здравствуйте, {first_name or 'пользователь'}!

Ваш Chat ID: <code>{chat_id}</code>

❌ Вы не зарегистрированы на сайте BeautyStudio.

📝 <b>Чтобы привязать бота:</b>
1. Зарегистрируйтесь на сайте: {getattr(settings, 'SITE_URL', 'https://hair-braider.ru')}
2. Войдите в профиль
3. Вставьте этот Chat ID в настройках Telegram
4. Включите уведомления
                    """
            
            self._send_message(chat_id, message)
            
        except Exception as e:
            logger.error(f"Ошибка в /start: {e}")
            self._send_message(chat_id, "❌ Произошла ошибка. Попробуйте позже.")
    
    def _handle_help(self, chat_id):
        message = """
🤖 <b>Помощь по боту BeautyStudio</b>

📌 <b>Команды:</b>
/start - Привязать бота к аккаунту
/help - Показать эту справку
/status - Проверить статус уведомлений

💡 <b>Как привязать бота:</b>
1. Нажмите /start
2. Если вы зарегистрированы на сайте - бот автоматически привяжется
3. Или вставьте ваш Chat ID в профиле на сайте

🌐 <b>Сайт:</b> {getattr(settings, 'SITE_URL', 'https://hair-braider.ru')}
        """
        self._send_message(chat_id, message)
    
    def _handle_status(self, chat_id):
        try:
            connection.close()
            chat_id_str = str(chat_id)
            user = User.objects.filter(telegram_chat_id=chat_id_str).first()
            
            if user:
                message = f"""
📊 <b>Статус уведомлений</b>

👤 Пользователь: {user.first_name or user.username}
📱 Chat ID: <code>{user.telegram_chat_id}</code>
🔔 Уведомления: {'✅ Включены' if user.telegram_notifications_enabled else '❌ Отключены'}
📝 Активных записей: {Appointment.objects.filter(user=user, status='confirmed').count()}

💡 Для отключения/включения уведомлений зайдите в профиль на сайте.
                """
            else:
                message = f"""
❌ Вы не привязаны к аккаунту BeautyStudio.

Нажмите /start для привязки, или вставьте ваш Chat ID в профиле на сайте.

Chat ID: <code>{chat_id}</code>
                """
            
            self._send_message(chat_id, message)
            
        except Exception as e:
            logger.error(f"Ошибка в /status: {e}")
            self._send_message(chat_id, "❌ Произошла ошибка. Попробуйте позже.")
    
    def _handle_unknown(self, chat_id):
        message = """
❓ <b>Неизвестная команда.</b>

Используйте:
/start - Привязать бота
/help - Получить справку
/status - Проверить статус
        """
        self._send_message(chat_id, message)