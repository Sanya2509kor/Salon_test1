# users/middleware.py

from django.shortcuts import render
from django.utils.deprecation import MiddlewareMixin
import re

EXEMPT_URLS = [
    r'^/admin/',
    r'^/static/',
    r'^/media/',
    r'^/user/login/',
    r'^/user/registration/',
    r'^/user/privacy-policy/',
    r'^/user/cookie-consent/',
    r'^/api/',
]

class CookieConsentMiddleware(MiddlewareMixin):
    """Middleware для проверки согласия на cookie"""
    
    def process_request(self, request):
        # Пропускаем если уже есть согласие
        if request.COOKIES.get('cookie_consent'):
            return None
        
        # Проверяем, нужно ли показывать баннер
        path = request.path_info
        for pattern in EXEMPT_URLS:
            if re.match(pattern, path):
                return None
        
        # Проверяем AJAX запросы
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return None
        
        # Если нужно показать баннер, добавляем флаг в request
        request.show_cookie_banner = True
        return None