from io import BytesIO
import os
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.forms import ValidationError
from django.core.cache import cache
import requests
from django.core.files import File


class User(AbstractUser):
    username = models.CharField(
        verbose_name='Ник',
        max_length=150,
        unique=True,
        blank=True,
        null=True
    )
    image = models.ImageField(upload_to='users_images', blank=True, null=True, verbose_name='Аватар')
    phone_number = models.CharField(
        verbose_name='Номер телефона', 
        max_length=12, 
        unique=True,
        blank=True,
        null=True,
        db_index=True,
        error_messages={
            'unique': "Пользователь с таким номером уже существует!",
        }
    )
    first_name = models.CharField(verbose_name='Имя', max_length=150, db_index=True)
    email = models.EmailField(blank=True, null=True, default='')
    count_comments = models.PositiveSmallIntegerField(verbose_name='Колличество комментариев может оставить', default=1, blank=True, null=True)
    telegram_id = models.BigIntegerField(unique=True, null=True, blank=True, db_index=True)
    telegram_username = models.CharField(max_length=32, blank=True, null=True)
    telegram_photo_url = models.URLField(blank=True, null=True)
    telegram_chat_id = models.CharField(max_length=100, blank=True, null=True, verbose_name='Chat ID')
    telegram_notifications_enabled = models.BooleanField(default=False, verbose_name='Уведомления в Telegram')
    
    edit_name = models.BooleanField(verbose_name='Изменять имя?', default=True)
    edit_username = models.BooleanField(verbose_name='Изменять имя пользователя?', default=True)
    

    USERNAME_FIELD = 'phone_number'
    REQUIRED_FIELDS = ['first_name', 'username']

    class Meta:
        db_table = 'user'
        verbose_name = 'Пользователя'
        verbose_name_plural = 'Пользователи'
        indexes = [
            models.Index(fields=['phone_number']),
            models.Index(fields=['telegram_id']),
            models.Index(fields=['first_name']),
        ]

    def __str__(self):
        return self.phone_number or self.username or str(self.id)
    
    def clean(self):
        if not self.phone_number and not self.telegram_id:
            raise ValidationError("Должен быть указан либо номер телефона, либо Telegram ID")

    def save_telegram_image(self):
        if self.telegram_photo_url and not self.image:
            try:
                response = requests.get(self.telegram_photo_url, timeout=10)
                response.raise_for_status()
                image_name = os.path.basename(self.telegram_photo_url)
                image_file = BytesIO(response.content)
                self.image.save(image_name, File(image_file), save=True)
                return True
            except Exception as e:
                print(f"Ошибка при загрузке изображения: {e}")
                return False
        return False
    
    def save(self, *args, **kwargs):
        self.save_telegram_image()
        super().save(*args, **kwargs)
        # Инвалидация кэша пользователя
        cache.delete(f'user_{self.pk}')
        cache.delete(f'user_phone_{self.phone_number}')


class PasswordResetCallSession(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Ожидает звонка'),
        ('confirmed', 'Подтвержден'),
        ('expired', 'Просрочен'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name='Пользователь')
    phone = models.CharField(max_length=20, verbose_name='Номер телефона')
    check_id = models.CharField(max_length=50, unique=False, verbose_name='ID проверки', db_index=True)
    call_phone = models.CharField(max_length=20, verbose_name='Номер для звонка')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending', verbose_name='Статус', db_index=True)
    created_at = models.DateTimeField(null=True, blank=True, auto_now_add=True, verbose_name='Создана')
    expires_at = models.DateTimeField(verbose_name='Истекает')
    reset_token = models.CharField(max_length=100, unique=True, null=True, blank=True, verbose_name='Токен сброса', db_index=True)
    
    class Meta:
        db_table = 'password_reset_call_session'
        verbose_name = 'Сессия восстановления пароля по звонку'
        verbose_name_plural = 'Сессии восстановления пароля по звонку'
        unique_together = [['check_id', 'status']]
        indexes = [
            models.Index(fields=['check_id', 'status']),
            models.Index(fields=['reset_token']),
            models.Index(fields=['expires_at']),
        ]
    
    def is_expired(self):
        from django.utils import timezone
        return timezone.now() > self.expires_at
    
    def save(self, *args, **kwargs):
        from django.utils import timezone
        from datetime import timedelta
        import secrets
        if not self.expires_at:
            self.expires_at = timezone.now() + timedelta(minutes=5)
        if not self.reset_token:
            self.reset_token = secrets.token_urlsafe(32)
        super().save(*args, **kwargs)
    
    def __str__(self):
        return f"{self.phone} - {self.status}"
    
    
    

from django.db import models
from django.utils import timezone
from django.contrib.auth import get_user_model

User = get_user_model()


class Broadcast(models.Model):
    """Модель для планирования массовых рассылок"""
    
    STATUS_CHOICES = [
        ('pending', 'Ожидает отправки'),
        ('sending', 'Отправляется'),
        ('completed', 'Завершена'),
        ('cancelled', 'Отменена'),
        ('failed', 'Ошибка'),
    ]
    
    title = models.CharField(
        max_length=200,
        verbose_name='Заголовок',
        help_text='Краткое описание рассылки для администратора'
    )
    message = models.TextField(
        verbose_name='Текст сообщения',
        help_text='HTML-разметка поддерживается'
    )
    
    send_at = models.DateTimeField(
        verbose_name='Время отправки',
        help_text='Укажите дату и время, когда нужно отправить рассылку'
    )
    
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='pending',
        verbose_name='Статус',
        db_index=True
    )
    
    # Фильтры для получателей
    only_enabled = models.BooleanField(
        default=True,
        verbose_name='Только с включенными уведомлениями'
    )
    only_with_chatid = models.BooleanField(
        default=True,
        verbose_name='Только с Chat ID'
    )
    
    # Статистика
    total_users = models.PositiveIntegerField(
        default=0,
        verbose_name='Всего получателей'
    )
    sent_count = models.PositiveIntegerField(
        default=0,
        verbose_name='Отправлено'
    )
    failed_count = models.PositiveIntegerField(
        default=0,
        verbose_name='Ошибок'
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Создана'
    )
    sent_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name='Отправлена'
    )
    
    class Meta:
        verbose_name = 'Рассылка'
        verbose_name_plural = 'Рассылки'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'send_at']),
            models.Index(fields=['send_at']),
        ]
    
    def __str__(self):
        return f"{self.title} ({self.get_status_display()})"
    
    def get_recipients_count(self):
        """Получает количество получателей по текущим фильтрам"""
        filter_kwargs = {}
        if self.only_enabled:
            filter_kwargs['telegram_notifications_enabled'] = True
        if self.only_with_chatid:
            filter_kwargs['telegram_chat_id__isnull'] = False
            filter_kwargs['telegram_chat_id__gt'] = ''
        
        return User.objects.filter(**filter_kwargs).count()
    
    def get_recipients(self):
        """Возвращает QuerySet получателей"""
        filter_kwargs = {}
        if self.only_enabled:
            filter_kwargs['telegram_notifications_enabled'] = True
        if self.only_with_chatid:
            filter_kwargs['telegram_chat_id__isnull'] = False
            filter_kwargs['telegram_chat_id__gt'] = ''
        
        return User.objects.filter(**filter_kwargs)
    
    def send(self):
        """Отправляет рассылку"""
        from bot.bot import send_telegram_notification
        
        if self.status == 'sending':
            return False
        
        self.status = 'sending'
        self.save(update_fields=['status'])
        
        users = self.get_recipients()
        self.total_users = users.count()
        self.save(update_fields=['total_users'])
        
        sent = 0
        failed = 0
        
        for user in users:
            if not user.telegram_chat_id:
                failed += 1
                continue
            
            # Персонализированное сообщение
            message = f"""
👋 Здравствуйте, {user.first_name or user.username}!

{self.message}
            """
            
            result = send_telegram_notification(user.telegram_chat_id, message)
            
            if result:
                sent += 1
            else:
                failed += 1
        
        self.sent_count = sent
        self.failed_count = failed
        self.sent_at = timezone.now()
        self.status = 'completed' if sent > 0 else 'failed'
        self.save(update_fields=['sent_count', 'failed_count', 'sent_at', 'status'])
        
        return True
    
    def cancel(self):
        """Отменяет рассылку"""
        if self.status == 'pending':
            self.status = 'cancelled'
            self.save(update_fields=['status'])
            return True
        return False


class BroadcastLog(models.Model):
    """Лог отправки сообщений"""
    broadcast = models.ForeignKey(
        Broadcast,
        on_delete=models.CASCADE,
        related_name='logs',
        verbose_name='Рассылка'
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        verbose_name='Пользователь'
    )
    status = models.BooleanField(
        default=False,
        verbose_name='Успешно'
    )
    error = models.TextField(
        blank=True,
        null=True,
        verbose_name='Ошибка'
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Время отправки'
    )
    
    class Meta:
        verbose_name = 'Лог рассылки'
        verbose_name_plural = 'Логи рассылок'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.broadcast.title} - {self.user.first_name} - {'✅' if self.status else '❌'}"



# users/models.py - добавьте новую модель

class UserConsent(models.Model):
    """Модель для хранения согласий пользователя"""
    
    CONSENT_TYPES = [
        ('personal_data', 'Обработка персональных данных'),
        ('email_newsletter', 'Email рассылка'),
        ('telegram_newsletter', 'Telegram рассылка'),
        ('photo_portfolio', 'Использование фото в портфолио'),
    ]
    
    user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='consents',
        verbose_name='Пользователь'
    )
    consent_type = models.CharField(
        max_length=50, 
        choices=CONSENT_TYPES,
        verbose_name='Тип согласия',
        db_index=True
    )
    is_agreed = models.BooleanField(
        default=True,
        verbose_name='Согласие получено'
    )
    ip_address = models.GenericIPAddressField(
        null=True, 
        blank=True,
        verbose_name='IP адрес'
    )
    user_agent = models.TextField(
        blank=True, 
        null=True,
        verbose_name='User Agent'
    )
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Дата получения'
    )
    updated_at = models.DateTimeField(
        auto_now=True,
        verbose_name='Дата изменения'
    )
    
    class Meta:
        db_table = 'user_consents'
        verbose_name = 'Согласие пользователя'
        verbose_name_plural = 'Согласия пользователей'
        unique_together = [['user', 'consent_type']]
        indexes = [
            models.Index(fields=['user', 'consent_type']),
            models.Index(fields=['created_at']),
        ]
    
    def __str__(self):
        return f"{self.user} - {self.get_consent_type_display()}"



# users/models.py - добавьте новую модель

class CookieConsent(models.Model):
    """Модель для хранения согласия на использование cookie"""
    
    user = models.ForeignKey(
        User, 
        on_delete=models.CASCADE, 
        related_name='cookie_consents',
        null=True,
        blank=True,
        verbose_name='Пользователь (если авторизован)'
    )
    
    consent_id = models.CharField(
        max_length=64,
        unique=True,
        db_index=True,
        verbose_name='ID согласия'
    )
    
    is_agreed = models.BooleanField(
        default=False,
        verbose_name='Согласие получено'
    )
    
    consent_type = models.CharField(
        max_length=50,
        default='all',
        choices=[
            ('all', 'Все cookie'),
            ('necessary', 'Только необходимые'),
            ('functional', 'Функциональные'),
            ('analytics', 'Аналитические'),
            ('marketing', 'Маркетинговые'),
        ],
        verbose_name='Тип согласия'
    )
    
    ip_address = models.GenericIPAddressField(
        null=True, 
        blank=True,
        verbose_name='IP адрес'
    )
    
    user_agent = models.TextField(
        blank=True, 
        null=True,
        verbose_name='User Agent'
    )
    
    created_at = models.DateTimeField(
        auto_now_add=True,
        verbose_name='Дата получения'
    )
    
    class Meta:
        db_table = 'cookie_consents'
        verbose_name = 'Согласие на cookie'
        verbose_name_plural = 'Согласия на cookie'
        indexes = [
            models.Index(fields=['consent_id']),
            models.Index(fields=['created_at']),
            models.Index(fields=['user', 'created_at']),
        ]
    
    def __str__(self):
        return f"Cookie consent {self.consent_id} - {self.is_agreed}"
    
    def save(self, *args, **kwargs):
        if not self.consent_id:
            import uuid
            self.consent_id = str(uuid.uuid4())
        super().save(*args, **kwargs)