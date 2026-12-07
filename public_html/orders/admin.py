from django.contrib import admin
from django.utils.html import format_html
from .models import AvailableDate, AvailableTime, Appointment
from django.conf import settings
from django.http import HttpResponseRedirect
from django.urls import reverse
from .choices import TIME_CHOICES
from django import forms


class AvailableTimeForm(forms.ModelForm):
    """Кастомная форма с выбором времени из списка"""
    time = forms.ChoiceField(
        choices=TIME_CHOICES,
        widget=forms.Select(attrs={'class': 'form-control'}),
        label='Время'
    )
    
    class Meta:
        model = AvailableTime
        fields = '__all__'


class AvailableTimeInline(admin.TabularInline):
    model = AvailableTime
    extra = 1
    form = AvailableTimeForm
    fields = ('time', 'available_for_products_display')
    readonly_fields = ('available_for_products_display',)
    
    def available_for_products_display(self, obj):
        if obj.pk and obj.available_for_products.exists():
            return ", ".join([p.name for p in obj.available_for_products.all()])
        return "✅ Все услуги"
    available_for_products_display.short_description = 'Доступно для'


@admin.register(AvailableDate)
class AvailableDateAdmin(admin.ModelAdmin):
    inlines = [AvailableTimeInline]
    list_display = ('date', 'products_display', 'times_count')
    list_filter = ('date', 'specific_products', 'exclude_products')
    search_fields = ('date',)
    exclude = ('exclude_products',) 
    # filter_horizontal = ('specific_products', 'exclude_products')
    
    def products_display(self, obj):
        products = obj.specific_products.all()
        if not products:
            return "✅ Все услуги"
        return ", ".join([p.name for p in products[:3]])
    products_display.short_description = 'Доступно для'
    
    def excluded_products_display(self, obj):
        products = obj.exclude_products.all()
        if not products:
            return "-"
        return ", ".join([p.name for p in products[:2]])
    excluded_products_display.short_description = 'Исключено'
    
    def times_count(self, obj):
        return obj.available_times.count()
    times_count.short_description = 'Слотов'


@admin.register(AvailableTime)
class AvailableTimeAdmin(admin.ModelAdmin):
    list_display = ('id', 'date', 'time', 'available_for_products_display', 'bookings_count')
    list_filter = ('date__date',)
    search_fields = ('date__date',)
    filter_horizontal = ('available_for_products',)
    
    def available_for_products_display(self, obj):
        products = obj.available_for_products.all()
        if not products:
            return "✅ Все услуги"
        return ", ".join([p.name for p in products[:2]])
    available_for_products_display.short_description = 'Доступно для'
    
    def bookings_count(self, obj):
        count = obj.appointments.count()
        if count == 0:
            return format_html('<span style="color: green;">0 записей</span>')
        else:
            services = ", ".join([a.product.name for a in obj.appointments.all()])
            return format_html('<span style="color: orange;">{} запись(ей): {}</span>', count, services)
    bookings_count.short_description = 'Записи'


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'phone', 'product', 'date_display', 'time_display', 'created_at', 'status')
    list_filter = ('product', 'date__date', 'created_at')
    search_fields = ('name', 'phone', 'comment')
    readonly_fields = ('created_at',)
    filter_horizontal = ('colors',)
    date_hierarchy = 'created_at'
    
    def date_display(self, obj):
        return obj.date.date.strftime('%d.%m.%Y')
    date_display.short_description = 'Дата'
    
    def time_display(self, obj):
        return obj.time.time.strftime('%H:%M')
    time_display.short_description = 'Время'



# Добавляем в админку переключатель режима
class BookingModeAdmin(admin.AdminSite):
    def get_urls(self):
        from django.urls import path
        urls = super().get_urls()
        custom_urls = [
            path('toggle-booking-mode/', self.admin_view(self.toggle_booking_mode), name='toggle_booking_mode'),
        ]
        return custom_urls + urls
    
    def toggle_booking_mode(self, request):
        from django.contrib import messages
        from django.conf import settings
        import os
        
        current_mode = getattr(settings, 'BOOKING_MODE', 'salon')
        new_mode = 'master' if current_mode == 'salon' else 'salon'
        
        # Обновляем .env (требуется доступ к файлу)
        env_path = os.path.join(settings.BASE_DIR, '.env')
        try:
            with open(env_path, 'r') as f:
                lines = f.readlines()
            
            with open(env_path, 'w') as f:
                for line in lines:
                    if line.startswith('BOOKING_MODE='):
                        f.write(f'BOOKING_MODE={new_mode}\n')
                    else:
                        f.write(line)
            
            messages.success(request, f'Режим изменён на: {new_mode}')
        except Exception as e:
            messages.error(request, f'Ошибка: {e}')
        
        return HttpResponseRedirect(reverse('admin:index'))



class BookingModeInfo(admin.AdminSite):
    def index(self, request, extra_context=None):
        context = {
            'booking_mode': getattr(settings, 'BOOKING_MODE', 'salon'),
            'booking_mode_display': 'Салон (несколько услуг в одно время)' if getattr(settings, 'BOOKING_MODE', 'salon') == 'salon' else 'Один мастер (одна запись в одно время)'
        }
        extra_context = extra_context or {}
        extra_context.update(context)
        return super().index(request, extra_context=extra_context)