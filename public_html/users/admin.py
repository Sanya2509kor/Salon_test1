# users/admin.py

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.utils.html import format_html
from django.http import HttpResponseRedirect
from .models import (
    User, 
    PasswordResetCallSession, 
    Broadcast, 
    BroadcastLog,
    UserConsent,
    CookieConsent
)


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ('id', 'phone_number', 'first_name', 'username', 'is_staff', 'avatar_preview', 'count_comments')
    list_filter = ('is_staff', 'is_active', 'edit_name', 'edit_username')
    search_fields = ('phone_number', 'first_name', 'username', 'email')
    readonly_fields = ('last_login', 'date_joined', 'telegram_id', 'telegram_username')
    
    fieldsets = (
        ('Основная информация', {
            'fields': ('phone_number', 'password', 'first_name', 'username', 'email')
        }),
        ('Аватар и Telegram', {
            'fields': ('image', 'telegram_id', 'telegram_username', 'telegram_photo_url', 'telegram_chat_id', 'telegram_notifications_enabled')
        }),
        ('Настройки', {
            'fields': ('count_comments', 'edit_name', 'edit_username')
        }),
        ('Права доступа', {
            'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')
        }),
        ('Даты', {
            'fields': ('last_login', 'date_joined'),
            'classes': ('collapse',)
        }),
    )
    
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('phone_number', 'first_name', 'username', 'password1', 'password2'),
        }),
    )
    
    ordering = ('-date_joined',)
    
    def avatar_preview(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="width: 40px; height: 40px; border-radius: 50%; object-fit: cover;" />', obj.image.url)
        return "-"
    avatar_preview.short_description = 'Аватар'


@admin.register(PasswordResetCallSession)
class PasswordResetCallSessionAdmin(admin.ModelAdmin):
    list_display = ('id', 'phone', 'status', 'created_at', 'expires_at', 'is_expired_display')
    list_filter = ('status', 'created_at')
    search_fields = ('phone', 'check_id', 'reset_token')
    readonly_fields = ('created_at', 'expires_at', 'check_id', 'call_phone', 'reset_token')
    
    def is_expired_display(self, obj):
        return obj.is_expired()
    is_expired_display.boolean = True
    is_expired_display.short_description = 'Просрочена'


@admin.register(Broadcast)
class BroadcastAdmin(admin.ModelAdmin):
    list_display = ['title', 'status', 'send_at', 'total_users', 'sent_count', 'failed_count', 'created_at']
    list_filter = ['status', 'only_enabled', 'only_with_chatid', 'created_at']
    search_fields = ['title', 'message']
    readonly_fields = ['total_users', 'sent_count', 'failed_count', 'created_at', 'sent_at', 'get_recipients_preview']
    
    fieldsets = (
        ('Основная информация', {
            'fields': ('title', 'message', 'send_at', 'status')
        }),
        ('Настройки получателей', {
            'fields': ('only_enabled', 'only_with_chatid', 'total_users', 'get_recipients_preview')
        }),
        ('Статистика', {
            'fields': ('sent_count', 'failed_count', 'created_at', 'sent_at')
        }),
    )
    
    actions = ['send_now', 'cancel_broadcast']
    
    def get_recipients_preview(self, obj):
        """Показывает получателей"""
        if obj.pk:
            count = obj.get_recipients_count()
            users = obj.get_recipients()[:10]
            
            if obj.total_users != count:
                obj.total_users = count
                obj.save(update_fields=['total_users'])
            
            user_list = '<br>'.join([f"• {u.first_name} (@{u.username}) - Chat ID: {u.telegram_chat_id}" for u in users])
            
            if count > 10:
                user_list += f'<br>... и ещё {count - 10} пользователей'
            
            if count == 0:
                return "<b>⚠️ Нет пользователей, удовлетворяющих условиям</b>"
            
            return f"<b>Всего: {count}</b><br>{user_list}"
        return "Сначала сохраните рассылку"
    get_recipients_preview.allow_tags = True
    get_recipients_preview.short_description = 'Получатели'
    
    def send_now(self, request, queryset):
        """Отправить сейчас"""
        for broadcast in queryset.filter(status='pending'):
            broadcast.send()
            self.message_user(request, f'Рассылка "{broadcast.title}" отправлена!')
        return HttpResponseRedirect(request.get_full_path())
    send_now.short_description = 'Отправить выбранные рассылки сейчас'
    
    def cancel_broadcast(self, request, queryset):
        """Отменить рассылку"""
        for broadcast in queryset.filter(status='pending'):
            broadcast.cancel()
            self.message_user(request, f'Рассылка "{broadcast.title}" отменена!')
        return HttpResponseRedirect(request.get_full_path())
    cancel_broadcast.short_description = 'Отменить выбранные рассылки'
    
    def save_model(self, request, obj, form, change):
        if not change:
            obj.status = 'pending'
        super().save_model(request, obj, form, change)


@admin.register(BroadcastLog)
class BroadcastLogAdmin(admin.ModelAdmin):
    list_display = ['broadcast', 'user', 'status', 'created_at']
    list_filter = ['status', 'created_at']
    search_fields = ['broadcast__title', 'user__first_name', 'user__username']
    readonly_fields = ['broadcast', 'user', 'status', 'error', 'created_at']
    
    def has_add_permission(self, request):
        return False
    
    def has_change_permission(self, request, obj=None):
        return False


# ===== АДМИНКА ДЛЯ СОГЛАСИЙ =====

@admin.register(UserConsent)
class UserConsentAdmin(admin.ModelAdmin):
    list_display = (
        'id', 
        'user', 
        'get_consent_type_display', 
        'is_agreed', 
        'created_at',
        'ip_address_preview'
    )
    list_filter = (
        'consent_type', 
        'is_agreed', 
        'created_at'
    )
    search_fields = (
        'user__first_name', 
        'user__phone_number', 
        'user__username',
        'ip_address',
        'consent_type'
    )
    readonly_fields = (
        'user',
        'consent_type',
        'is_agreed',
        'ip_address',
        'user_agent',
        'created_at',
        'updated_at'
    )
    
    fieldsets = (
        ('Информация о пользователе', {
            'fields': ('user', 'consent_type', 'is_agreed')
        }),
        ('Техническая информация', {
            'fields': ('ip_address', 'user_agent', 'created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )
    
    ordering = ('-created_at',)
    
    def get_consent_type_display(self, obj):
        """Отображает название типа согласия"""
        consent_types = dict(UserConsent.CONSENT_TYPES)
        return consent_types.get(obj.consent_type, obj.consent_type)
    get_consent_type_display.short_description = 'Тип согласия'
    get_consent_type_display.admin_order_field = 'consent_type'
    
    def ip_address_preview(self, obj):
        """Сокращенный IP адрес"""
        if obj.ip_address:
            return format_html(
                '<span style="font-family: monospace; background: #f1f3f5; padding: 2px 6px; border-radius: 4px; font-size: 12px;">{}</span>',
                obj.ip_address
            )
        return '-'
    ip_address_preview.short_description = 'IP адрес'
    
    def has_add_permission(self, request):
        """Запрещаем создание согласий через админку"""
        return False
    
    def has_change_permission(self, request, obj=None):
        """Разрешаем только просмотр"""
        return False
    
    def get_actions(self, request):
        """Убираем массовые действия"""
        actions = super().get_actions(request)
        if 'delete_selected' in actions:
            del actions['delete_selected']
        return actions


# ===== АДМИНКА ДЛЯ COOKIE СОГЛАСИЙ =====

@admin.register(CookieConsent)
class CookieConsentAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'consent_id_short',
        'user',
        'is_agreed',
        'get_consent_type_display',
        'created_at',
        'ip_address_short'
    )
    list_filter = (
        'is_agreed',
        'consent_type',
        'created_at'
    )
    search_fields = (
        'consent_id',
        'user__first_name',
        'user__phone_number',
        'user__username',
        'ip_address'
    )
    readonly_fields = (
        'consent_id',
        'user',
        'is_agreed',
        'consent_type',
        'ip_address',
        'user_agent',
        'created_at'
    )
    
    fieldsets = (
        ('Информация о согласии', {
            'fields': ('consent_id', 'user', 'is_agreed', 'consent_type')
        }),
        ('Техническая информация', {
            'fields': ('ip_address', 'user_agent', 'created_at'),
            'classes': ('collapse',)
        }),
    )
    
    ordering = ('-created_at',)
    
    def consent_id_short(self, obj):
        """Сокращенный ID согласия"""
        return format_html(
            '<span style="font-family: monospace; background: #e9ecef; padding: 2px 8px; border-radius: 4px; font-size: 12px;">{}</span>',
            obj.consent_id[:12] + '...'
        )
    consent_id_short.short_description = 'ID согласия'
    
    def get_consent_type_display(self, obj):
        """Отображает название типа cookie"""
        consent_types = dict(obj._meta.get_field('consent_type').choices)
        return consent_types.get(obj.consent_type, obj.consent_type)
    get_consent_type_display.short_description = 'Тип cookie'
    get_consent_type_display.admin_order_field = 'consent_type'
    
    def ip_address_short(self, obj):
        """Сокращенный IP адрес"""
        if obj.ip_address:
            return format_html(
                '<span style="font-family: monospace; background: #f1f3f5; padding: 2px 6px; border-radius: 4px; font-size: 12px;">{}</span>',
                obj.ip_address
            )
        return '-'
    ip_address_short.short_description = 'IP адрес'
    
    def has_add_permission(self, request):
        """Запрещаем создание согласий через админку"""
        return False
    
    def has_change_permission(self, request, obj=None):
        """Разрешаем только просмотр"""
        return False
    
    def get_actions(self, request):
        """Убираем массовые действия"""
        actions = super().get_actions(request)
        if 'delete_selected' in actions:
            del actions['delete_selected']
        return actions


# ===== ДОПОЛНИТЕЛЬНЫЕ НАСТРОЙКИ ДЛЯ АДМИНКИ =====

# Настройка заголовка админки
admin.site.site_header = 'BeautyStudio Администрирование'
admin.site.site_title = 'BeautyStudio Admin'
admin.site.index_title = 'Управление сайтом BeautyStudio'

# Группировка моделей в админке
# Для этого нужно создать приложение с группировкой или использовать 
# сторонние пакеты, но это опционально