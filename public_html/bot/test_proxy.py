# test_proxy.py

import requests

BOT_TOKEN = "8562600230:AAEGaTJcjuiDz7BAaQRPsFlJwYhIelskNrw"  # Замените на ваш токен

proxies = {
    'http': 'socks5://fast.proxytg.space:8443',
    'https': 'socks5://fast.proxytg.space:8443'
}

url = f"https://api.telegram.org/bot{BOT_TOKEN}/getMe"

print("🔄 Проверка прокси...")

try:
    response = requests.get(url, proxies=proxies, timeout=15)
    print(f"✅ Статус: {response.status_code}")
    print(f"📦 Ответ: {response.json()}")
except Exception as e:
    print(f"❌ Ошибка: {e}")