import random
import re
from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm, UserChangeForm
from users.models import User, UserConsent
from django.contrib.auth import get_user_model


class UserLoginForm(AuthenticationForm):
    username = forms.CharField(
        label="Номер телефона",
        max_length=12,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': '+7 (999) 999-99-99'}),
    )
    password = forms.CharField(
        label="Пароль",
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Введите пароль'}),
    )

    class Meta:
        model = User
        fields = ['username', 'password']


class UserRegistrationForm(UserCreationForm):
    USERNAME_LIST = ['ТихаяКосичка', 'РыжаяЛента', 'ШелковыйХвост', 'ПушистыйЛучик', 'СоннаяПрядь', 
                     'СмелаяЗизи', 'ЛасковаяВолна', 'БыстраяИгла', 'БелаяКоса', 'МедныйЛокон', 
                     'ДредныйЕнот', 'ХаерНиндзя', 'BraidQuest', 'ХочуКосы', 'ЖдуМастера', 
                     'ЛюблюПлетение', 'НовыйОбраз', 'БоберПлетельщик', 'SilentBraid', 'HappyKnot']
    
    first_name = forms.CharField(
        label='Имя',
        widget=forms.TextInput(attrs={
            'class': 'form-input', 
            'placeholder': 'Как к вам обращаться?',
            'id': 'id_first_name'
        }),
        max_length=150,
        error_messages={
            'required': 'Пожалуйста, введите ваше имя',
            'max_length': 'Имя не может быть длиннее 150 символов'
        }
    )
    
    phone_number = forms.CharField(
        label='Номер телефона',
        widget=forms.TextInput(attrs={
            'class': 'form-input', 
            'placeholder': '+7 (999) 999-99-99',
            'id': 'id_phone_number',
            'maxlength': '16'
        }),
        error_messages={
            'required': 'Пожалуйста, введите номер телефона'
        }
    )
    
    password1 = forms.CharField(
        label="Пароль",
        widget=forms.PasswordInput(attrs={
            'class': 'form-input', 
            'placeholder': 'Придумайте надёжный пароль',
            'id': 'id_password1'
        }),
        min_length=6,
        error_messages={
            'required': 'Введите пароль',
            'min_length': 'Пароль должен содержать минимум 6 символов'
        }
    )
    
    password2 = forms.CharField(
        label="Подтверждение пароля",
        widget=forms.PasswordInput(attrs={
            'class': 'form-input', 
            'placeholder': 'Повторите пароль',
            'id': 'id_password2'
        }),
        error_messages={
            'required': 'Подтвердите пароль'
        }
    )
    
    # ===== ПОЛЯ СОГЛАСИЙ =====
    
    # 1. ОБЯЗАТЕЛЬНОЕ согласие на обработку персональных данных (ФЗ-152)
    consent_personal_data = forms.BooleanField(
        label='Я согласен(на) на обработку персональных данных',
        required=True,
        error_messages={
            'required': 'Для регистрации необходимо дать согласие на обработку персональных данных'
        },
        widget=forms.CheckboxInput(attrs={
            'class': 'form-checkbox',
            'id': 'consent_personal_data'
        })
    )
    
    # 2. НЕОБЯЗАТЕЛЬНОЕ согласие на email рассылку (ФЗ-38)
    consent_email_newsletter = forms.BooleanField(
        label='Я согласен(на) получать информационные и рекламные рассылки на email',
        required=False,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-checkbox',
            'id': 'consent_email_newsletter'
        })
    )
    
    # 3. НЕОБЯЗАТЕЛЬНОЕ согласие на Telegram рассылку (ФЗ-38)
    consent_telegram_newsletter = forms.BooleanField(
        label='Я согласен(на) получать информационные и рекламные уведомления в Telegram',
        required=False,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-checkbox',
            'id': 'consent_telegram_newsletter'
        })
    )
    
    # 4. НЕОБЯЗАТЕЛЬНОЕ согласие на фото в портфолио
    consent_photo_portfolio = forms.BooleanField(
        label='Я согласен(на) на использование моих фотографий в портфолио и социальных сетях',
        required=False,
        widget=forms.CheckboxInput(attrs={
            'class': 'form-checkbox',
            'id': 'consent_photo_portfolio'
        })
    )

    class Meta:
        model = User
        fields = ['first_name', 'phone_number', 'password1', 'password2']
    
    def __init__(self, *args, **kwargs):
        # Сохраняем request для получения IP и User-Agent
        self.request = kwargs.pop('request', None)
        super().__init__(*args, **kwargs)
        
        # Убираем стандартные help_text
        self.fields['password1'].help_text = None
        self.fields['password2'].help_text = None
        
        # Добавляем классы для всех полей
        for field_name, field in self.fields.items():
            if hasattr(field.widget, 'attrs'):
                if 'class' not in field.widget.attrs:
                    field.widget.attrs['class'] = 'form-input'

    def clean_phone_number(self):
        phone_number = self.cleaned_data.get('phone_number')
        if not phone_number:
            raise ValidationError('Введите номер телефона')
        
        # Очистка номера
        cleaned = re.sub(r'[^\d+]', '', phone_number)
        
        # Приводим к формату +7XXXXXXXXXX
        if cleaned.startswith('8'):
            cleaned = '+7' + cleaned[1:]
        elif cleaned.startswith('7') and not cleaned.startswith('+7'):
            cleaned = '+' + cleaned
        elif cleaned.startswith('9') and len(cleaned) == 10:
            # Если ввели просто 10 цифр (без кода)
            cleaned = '+7' + cleaned
        
        # Проверяем длину (должно быть +7 + 10 цифр)
        if not re.match(r'^\+7\d{10}$', cleaned):
            raise ValidationError('Введите корректный номер телефона (например: +7 999 123 45 67)')
        
        # Проверяем уникальность
        if User.objects.filter(phone_number=cleaned).exists():
            raise ValidationError('Пользователь с таким номером телефона уже существует.')
        
        return cleaned
    
    def clean_password2(self):
        password1 = self.cleaned_data.get('password1')
        password2 = self.cleaned_data.get('password2')
        
        if password1 and password2 and password1 != password2:
            raise ValidationError('Пароли не совпадают')
        
        return password2
    
    def clean_consent_personal_data(self):
        consent = self.cleaned_data.get('consent_personal_data')
        if not consent:
            raise ValidationError('Для регистрации необходимо дать согласие на обработку персональных данных')
        return consent
    
    def clean_first_name(self):
        first_name = self.cleaned_data.get('first_name')
        if first_name:
            first_name = first_name.strip()
            if len(first_name) < 2:
                raise ValidationError('Имя должно содержать минимум 2 символа')
        return first_name

    def save(self, commit=True):
        # Генерируем уникальный username
        while True:
            username = f"{random.choice(self.USERNAME_LIST)}{random.randint(1, 999)}"
            if not User.objects.filter(username=username).exists():
                self.instance.username = username
                break
        
        # Сохраняем пользователя
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password1'])
        
        # Убеждаемся, что телефон сохранён в правильном формате
        user.phone_number = self.cleaned_data.get('phone_number')
        
        if commit:
            user.save()
            
            # Сохраняем согласия
            self._save_consents(user)
            
        return user
    
    def _save_consents(self, user):
        """Сохраняет все согласия пользователя"""
        # Получаем IP и User-Agent
        ip_address = None
        user_agent = None
        
        if self.request:
            # Получаем реальный IP через proxy
            ip_address = self.request.META.get('HTTP_X_FORWARDED_FOR', '').split(',')[0].strip()
            if not ip_address:
                ip_address = self.request.META.get('REMOTE_ADDR')
            user_agent = self.request.META.get('HTTP_USER_AGENT', '')
        
        # Список согласий с их значениями
        consents_data = {
            'personal_data': self.cleaned_data.get('consent_personal_data', False),
            'email_newsletter': self.cleaned_data.get('consent_email_newsletter', False),
            'telegram_newsletter': self.cleaned_data.get('consent_telegram_newsletter', False),
            'photo_portfolio': self.cleaned_data.get('consent_photo_portfolio', False),
        }
        
        # Сохраняем каждое согласие
        for consent_type, is_agreed in consents_data.items():
            if is_agreed:
                try:
                    UserConsent.objects.create(
                        user=user,
                        consent_type=consent_type,
                        is_agreed=True,
                        ip_address=ip_address,
                        user_agent=user_agent
                    )
                except Exception as e:
                    # Логируем ошибку, но не прерываем регистрацию
                    print(f"Error saving consent {consent_type}: {e}")


class ProfileForm(UserChangeForm):
    class Meta:
        model = User
        fields = ("image", "first_name", "username", "phone_number", "email", 'telegram_chat_id', 'telegram_notifications_enabled')
        widgets = {
            'telegram_chat_id': forms.TextInput(attrs={
                'placeholder': 'Введите ваш Chat ID из бота',
                'class': 'form-input'
            }),
            'telegram_notifications_enabled': forms.CheckboxInput(attrs={
                'class': 'form-check-input'
            }),
        }
    
    image = forms.ImageField(required=False)
    first_name = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control'}))
    username = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control'}))
    email = forms.CharField(required=False, widget=forms.EmailInput(attrs={'class': 'form-control'}))

    def __init__(self, *args, **kwargs):
        self.edit_name = kwargs.pop('edit_name', True)
        self.edit_username = kwargs.pop('edit_username', True)
        super().__init__(*args, **kwargs)
        
        if not self.edit_name:
            self.fields['first_name'].widget.attrs['readonly'] = True
        if not self.edit_username:
            self.fields['username'].widget.attrs['readonly'] = True
            
    def clean_telegram_chat_id(self):
        chat_id = self.cleaned_data.get('telegram_chat_id')
        if chat_id:
            import re
            if not re.match(r'^-?\d+$', chat_id):
                raise forms.ValidationError('Chat ID должен состоять только из цифр')
        return chat_id


class PasswordResetRequestForm(forms.Form):
    phone_number = forms.CharField(
        label='Номер телефона',
        max_length=20,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': '+7 (999) 999-99-99'
        })
    )
    
    def clean_phone_number(self):
        phone_number = self.cleaned_data['phone_number']
        phone_number = re.sub(r'[^\d+]', '', phone_number)
        
        if phone_number.startswith('8'):
            phone_number = '+7' + phone_number[1:]
        elif not phone_number.startswith('+'):
            phone_number = '+' + phone_number
        
        cleaned_phone = ''.join(filter(str.isdigit, phone_number))
        if cleaned_phone.startswith('8'):
            cleaned_phone = '7' + cleaned_phone[1:]
        elif cleaned_phone.startswith('7') and not cleaned_phone.startswith('+7'):
            cleaned_phone = cleaned_phone
        else:
            cleaned_phone = cleaned_phone.lstrip('+')
        
        try:
            user = User.objects.get(phone_number__contains=cleaned_phone[-10:])
            self.cleaned_user = user
        except User.DoesNotExist:
            raise forms.ValidationError('Пользователь с таким номером телефона не найден')
        except User.MultipleObjectsReturned:
            pass
        
        return phone_number


class PasswordResetConfirmForm(forms.Form):
    new_password1 = forms.CharField(
        label='Новый пароль',
        widget=forms.PasswordInput(attrs={'class': 'form-control'}),
        min_length=6
    )
    new_password2 = forms.CharField(
        label='Подтверждение пароля',
        widget=forms.PasswordInput(attrs={'class': 'form-control'})
    )
    
    def clean(self):
        cleaned_data = super().clean()
        password1 = cleaned_data.get('new_password1')
        password2 = cleaned_data.get('new_password2')
        
        if password1 and password2 and password1 != password2:
            raise forms.ValidationError('Пароли не совпадают')
        return cleaned_data