from orders.models import AvailableTime
from datetime import time

# Список разрешённых значений
allowed_times = [
    '06:00', '06:30', '07:00', '07:30', '08:00', '08:30',
    '09:00', '09:30', '10:00', '10:30', '11:00', '11:30',
    '12:00', '12:30', '13:00', '13:30', '14:00', '14:30',
    '15:00', '15:30', '16:00', '16:30', '17:00', '17:30',
    '18:00', '18:30', '19:00', '19:30', '20:00', '20:30',
    '21:00', '21:30', '22:00', '22:30', '23:00', '23:30',
    '00:00'
]

# Сначала просто посмотрим, какие значения есть
print("Существующие значения времени:")
for time_obj in AvailableTime.objects.all():
    time_str = time_obj.time.strftime('%H:%M')
    print(f"  {time_str} - {'✅' if time_str in allowed_times else '❌ НЕТ В СПИСКЕ'}")

# Удаляем записи с временем, которого нет в списке
deleted_count = 0
for time_obj in AvailableTime.objects.all():
    time_str = time_obj.time.strftime('%H:%M')
    if time_str not in allowed_times:
        print(f"🗑️ Удаляем: {time_str}")
        time_obj.delete()
        deleted_count += 1

print(f"\n✅ Удалено записей: {deleted_count}")