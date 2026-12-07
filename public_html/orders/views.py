from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render, redirect
from django.urls import reverse_lazy
from django.core.cache import cache
from main.models import Color, Product
from .forms import AppointmentForm
from .models import AvailableDate, AvailableTime, Appointment
from django.contrib.auth.mixins import UserPassesTestMixin, LoginRequiredMixin
from django.views.generic import CreateView, ListView
from django.db import transaction
from django.contrib import messages
from django.utils import timezone
from django.views.decorators.cache import cache_page
from django.views.decorators.vary import vary_on_headers
from django.utils.decorators import method_decorator
from .telegram_service import TelegramNotifier, send_telegram_async
from threading import Thread
from bot.bot import send_user_appointment_notification


class AppointmentView(LoginRequiredMixin, CreateView):
    model = Appointment
    form_class = AppointmentForm
    template_name = 'orders/appointment.html'
    success_url = reverse_lazy('main:index')

    def handle_no_permission(self):
        messages.warning(self.request, 'Для записи войдите в аккаунт или зарегистрируйтесь!')
        return redirect('user:login')

    def get_initial(self):
        initial = super().get_initial()
        product_id = self.request.GET.get('product_id')
        if product_id:
            initial['product'] = product_id
        
        if self.request.user.is_authenticated:
            initial['name'] = self.request.user.get_full_name() or self.request.user.username
        
        if hasattr(self.request.user, 'phone_number') and self.request.user.phone_number:
            initial['phone'] = self.request.user.phone_number

        # 🔧 ИСПРАВЛЕНИЕ: Просто передаем список ID, форма сама преобразует в QuerySet
        colors = self.request.GET.getlist('colors', [])
        if colors:
            initial['colors'] = [int(c) for c in colors if c.isdigit()]
        
        return initial

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'Запись'
        context['colors'] = Color.objects.all()
        
        make_appoint = True
        if self.request.user.is_authenticated and not self.request.user.is_superuser:
            today = timezone.now().date()
            appointments_count = Appointment.objects.filter(
                user=self.request.user,
                date__date__gte=today
            ).count()
            
            if appointments_count >= 3:
                messages.warning(self.request, 'У вас уже есть 3 активные записи!')
                make_appoint = False
        
        context['make_appoint'] = make_appoint
        return context

    @transaction.atomic
    def form_valid(self, form):
        try:
            time_slot = form.cleaned_data['time']
            product = form.cleaned_data['product']
            
            # Блокировка для предотвращения гонок
            locked_time_slot = AvailableTime.objects.select_for_update().get(pk=time_slot.pk)
            
            # Проверяем, доступно ли время для этой услуги
            if not locked_time_slot.is_available_for_product(product):
                # Уточняем причину
                booking_mode = getattr(settings, 'BOOKING_MODE', 'salon')
                if booking_mode == 'master':
                    form.add_error('time', 'Это время уже занято. Выберите другое время.')
                else:
                    form.add_error('time', 'На это время уже есть запись на эту услугу. Выберите другое время.')
                return self.form_invalid(form)
            
            # Создаем запись (без изменения freely, так как этого поля нет)
            self.object = form.save(commit=False)
            self.object.time = locked_time_slot
            
            if self.request.user.is_authenticated:
                self.object.user = self.request.user
            
            self.object.save()
            form.save_m2m()
            
            # Инвалидация кэша
            cache.delete('available_dates')
            cache.delete('appointments_list')
            
            # Отправка уведомления в Telegram
            try:
                notifier = TelegramNotifier()
                notifier.send_appointment_notification(self.object)
            except Exception as e:
                print(f"Telegram error: {e}")
                
            send_user_appointment_notification(self.object, 'new')
            
            messages.success(self.request, 'Запись успешно создана!')
            return super().form_valid(form)
            
        except AvailableTime.DoesNotExist:
            form.add_error('time', 'Выбранное время не найдено')
            return self.form_invalid(form)
        except Exception as e:
            form.add_error(None, f'Произошла ошибка: {str(e)}')
            return self.form_invalid(form)

    def form_invalid(self, form):
        messages.error(self.request, 'Пожалуйста, исправьте ошибки в форме')
        return super().form_invalid(form)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['user'] = self.request.user
        return kwargs


@vary_on_headers('X-Requested-With')
def load_times(request):
    """AJAX загрузка доступных временных слотов"""
    date_id = request.GET.get('date')
    product_id = request.GET.get('product')
        
    if not date_id:
        return HttpResponse('<option value="">Не указана дата</option>')
    
    if not product_id:
        return HttpResponse('<option value="">Сначала выберите услугу</option>')
    
    try:
        date_obj = AvailableDate.objects.get(id=date_id)
        product = Product.objects.get(id=product_id)
        
        # Получаем все слоты для этой даты
        all_times = AvailableTime.objects.filter(date_id=date_id).order_by('time')
        
        # Фильтруем доступные слоты
        available_times = []
        for time_slot in all_times:
            if time_slot.is_available_for_product(product):
                available_times.append(time_slot)
        
        # Формируем HTML
        if available_times:
            html = '<option value="">---------</option>'
            for time_slot in available_times:
                html += f'<option value="{time_slot.id}">{time_slot.time.strftime("%H:%M")}</option>'
        else:
            html = '<option value="">Нет свободного времени</option>'
        
        return HttpResponse(html)
        
    except AvailableDate.DoesNotExist:
        return HttpResponse('<option value="">Дата не найдена</option>')
    except Product.DoesNotExist:
        return HttpResponse('<option value="">Услуга не найдена</option>')
    except Exception as e:
        return HttpResponse(f'<option value="">Ошибка: {str(e)[:50]}</option>')


def load_dates(request):
    """AJAX загрузка доступных дат после выбора услуги"""
    product_id = request.GET.get('product')
    
    if not product_id:
        return JsonResponse({'dates': []})
    
    try:
        product = Product.objects.get(id=product_id)
        current_date = timezone.localtime(timezone.now()).date()
                
        # Получаем ВСЕ даты, начиная с сегодняшней
        all_dates = AvailableDate.objects.filter(
            date__gte=current_date
        ).order_by('date')
                
        available_dates = []
        for date_obj in all_dates:            
            # Проверяем доступность даты для этой услуги
            if date_obj.is_available_for_product(product):
                # Дополнительно проверяем, есть ли свободное время
                available_times = []
                for time_slot in date_obj.available_times.all().order_by('time'):
                    if time_slot.is_available_for_product(product):
                        available_times.append(time_slot)
                
                if available_times:
                    available_dates.append({
                        'id': date_obj.id,
                        'date': date_obj.date.strftime('%d.%m.%Y'),
                        'date_iso': date_obj.date.isoformat(),
                        'times_count': len(available_times)
                    })
        return JsonResponse({'dates': available_dates})
        
    except Product.DoesNotExist:
        return JsonResponse({'dates': []})
    except Exception as e:
        return JsonResponse({'dates': [], 'error': str(e)})


class ListOrdersView(UserPassesTestMixin, ListView):
    model = Appointment
    context_object_name = 'orders'
    template_name = 'orders/list_orders.html'
    paginate_by = 6
    raise_exception = True
    permission_denied_message = "Доступ запрещен"

    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.is_staff

    def handle_no_permission(self):
        raise Http404("Страница не найдена")

    def get_queryset(self):
        today = timezone.now().date()
        return Appointment.objects.select_related(
            'product', 'date', 'time', 'user'
        ).prefetch_related(
            'colors'
        ).order_by('-date__date', '-time__time')
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['today'] = timezone.now().date()
        context['title'] = 'Ближайшие записи'
        return context


class ListOrdersTodayView(UserPassesTestMixin, ListView):
    model = Appointment
    context_object_name = 'orders'
    template_name = 'orders/list_orders_today.html'
    paginate_by = 1
    raise_exception = True
    permission_denied_message = "Доступ запрещен"

    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.is_staff

    def handle_no_permission(self):
        raise Http404("Страница не найдена")

    def get_queryset(self):
        today = timezone.now().date()
        return Appointment.objects.filter(
            date__date=today
        ).select_related(
            'product', 'date', 'time', 'user'
        ).prefetch_related(
            'colors'
        ).order_by('time__time')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['today'] = timezone.now().date()
        context['title'] = 'Записи на сегодня'
        return context
    
    
    
# отправка уведомлений утром и за 2 часа настроить crontab
    
# orders/views.py - исправленная версия

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from datetime import timedelta
from django.utils import timezone
from .telegram_service import TelegramNotifier
from .models import Appointment
from bot.bot import send_user_appointment_notification  # 👈 ДОБАВЬТЕ ЭТОТ ИМПОРТ


# orders/views.py

@csrf_exempt
def send_reminders(request):
    """
    Отправляет напоминания:
    - администратору (утром и за 2 часа)
    - пользователям (утром и за 2 часа)
    """
    try:
        now = timezone.localtime(timezone.now())
        notifier = TelegramNotifier()
        reminders_sent = 0
        messages = []
        
        # ============================================
        # 1. УТРЕННИЕ НАПОМИНАНИЯ (в 9:00)
        # ============================================
        if now.hour == 18 and now.minute == 32:
            today_appointments = Appointment.objects.filter(
                date__date=now.date(),
                day_reminder_sent=False
            ).select_related('user', 'date', 'time', 'product').order_by('time__time')
            
            if today_appointments.exists():
                # ---- Администратору (список всех записей) ----
                if notifier.send_day_reminder_bulk_detailed(today_appointments):
                    count = today_appointments.count()
                    reminders_sent += count
                    messages.append(f"✅ Утреннее уведомление администратору: {count} записей")
                else:
                    messages.append("❌ Ошибка отправки администратору")
                
                # ---- Пользователям (каждому отдельно) ----
                user_sent = 0
                for appointment in today_appointments:
                    if send_user_appointment_notification(appointment, 'morning'):
                        user_sent += 1
                    # Отмечаем, что уведомление отправлено
                    appointment.day_reminder_sent = True
                    appointment.save(update_fields=['day_reminder_sent'])
                
                messages.append(f"✅ Утренние уведомления пользователям: {user_sent}")
                reminders_sent += user_sent
            else:
                messages.append("📅 На сегодня записей нет")
        
        # ============================================
        # 2. НАПОМИНАНИЯ ЗА 2 ЧАСА
        # ============================================
        two_hours_later = now + timedelta(hours=2)


        appointments_2h = Appointment.objects.filter(
            date__date=now.date(),
            time__time__gte=now.time(),
            time__time__lte=two_hours_later.time(),
            reminder_2h_sent=False
        ).select_related('date', 'time', 'product', 'user').order_by('time__time')
        
        # appointments_2h = Appointment.objects.filter(
        #     date__date=two_hours_later.date(),
        #     time__time__hour=two_hours_later.hour,
        #     time__time__minute=two_hours_later.minute,
        #     reminder_2h_sent=False
        # ).select_related('user', 'date', 'time', 'product')
        
        for appointment in appointments_2h:
            # ---- Администратору ----
            if notifier.send_reminder_2h(appointment):
                reminders_sent += 1
                messages.append(f"✅ Администратору: {appointment.name} в {appointment.time.time.strftime('%H:%M')}")
            else:
                messages.append(f"❌ Администратору: ошибка для {appointment.name}")
            
            # ---- Пользователю ----
            if send_user_appointment_notification(appointment, 'reminder'):
                reminders_sent += 1
                messages.append(f"✅ Пользователю: {appointment.name} в {appointment.time.time.strftime('%H:%M')}")
            else:
                messages.append(f"❌ Пользователю: ошибка для {appointment.name}")
            
            # Отмечаем, что уведомление отправлено
            appointment.reminder_2h_sent = True
            appointment.save(update_fields=['reminder_2h_sent'])
        
        return JsonResponse({
            'status': 'success',
            'reminders_sent': reminders_sent,
            'time_checked': str(now),
            'messages': messages
        })
        
    except Exception as e:
        return JsonResponse({
            'status': 'error',
            'message': str(e)
        }, status=500)