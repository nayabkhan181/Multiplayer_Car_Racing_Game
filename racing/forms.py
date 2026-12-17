from django import forms
from django.contrib.auth import authenticate
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Car, PlayerProfile, RaceRoom, Track


class LoginForm(forms.Form):
    identifier = forms.CharField(
        label='Username or Email',
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter username or email',
            'autocomplete': 'username',
        }),
    )
    password = forms.CharField(
        label='Password',
        widget=forms.PasswordInput(attrs={
            'class': 'form-input',
            'placeholder': 'Enter your password',
            'autocomplete': 'current-password',
        }),
    )

    def __init__(self, request=None, *args, **kwargs):
        self.request = request
        self.user_cache = None
        super().__init__(*args, **kwargs)

    def clean(self):
        cleaned_data = super().clean()
        identifier = (cleaned_data.get('identifier') or '').strip()
        password = cleaned_data.get('password')

        if identifier and password:
            username = identifier
            if '@' in identifier:
                matched_user = User.objects.filter(email__iexact=identifier).first()
                if matched_user:
                    username = matched_user.username
            self.user_cache = authenticate(self.request, username=username, password=password)
            if self.user_cache is None:
                raise forms.ValidationError('Invalid username/email or password.')
            if not self.user_cache.is_active:
                raise forms.ValidationError('This account is inactive.')
        return cleaned_data

    def get_user(self):
        return self.user_cache


class RegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ('username', 'email')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['username'].widget.attrs.update({'placeholder': 'Choose a racer username'})
        self.fields['email'].widget.attrs.update({'placeholder': 'you@example.com'})
        self.fields['password1'].label = 'Password'
        self.fields['password1'].widget.attrs.update({'placeholder': 'Create a strong password'})
        self.fields['password2'].label = 'Confirm Password'
        self.fields['password2'].widget.attrs.update({'placeholder': 'Confirm your password'})
        for field in self.fields.values():
            field.widget.attrs.update({'class': 'form-input'})


class ProfileUpdateForm(forms.ModelForm):
    email = forms.EmailField(required=False)

    class Meta:
        model = PlayerProfile
        fields = ('avatar', 'avatar_preset', 'bio')
        widgets = {
            'bio': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'Tell racers about yourself...'}),
            'avatar_preset': forms.HiddenInput(),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)
        if user:
            self.fields['email'].initial = user.email
        self.fields['email'].widget.attrs.update({'class': 'form-input'})
        self.fields['avatar'].widget.attrs.update({'class': 'form-file'})


class CreateRoomForm(forms.ModelForm):
    class Meta:
        model = RaceRoom
        fields = ('name', 'track', 'max_players', 'is_private')
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. Midnight Drift Lobby'}),
            'track': forms.Select(attrs={'class': 'form-input'}),
            'max_players': forms.Select(
                choices=[(2, '2 Players'), (3, '3 Players'), (4, '4 Players'), (6, '6 Players')],
                attrs={'class': 'form-input'},
            ),
            'is_private': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['track'].queryset = Track.objects.filter(is_active=True)


class JoinRoomForm(forms.Form):
    code = forms.CharField(
        max_length=8,
        widget=forms.TextInput(
            attrs={
                'class': 'form-input code-input',
                'placeholder': 'ENTER 6-CHAR CODE',
                'style': 'text-transform: uppercase;',
            }
        ),
    )

    def clean_code(self):
        return self.cleaned_data['code'].strip().upper()


class AdminCarForm(forms.ModelForm):
    class Meta:
        model = Car
        fields = (
            'name',
            'slug',
            'description',
            'body_style',
            'primary_color',
            'accent_color',
            'top_speed',
            'acceleration',
            'handling',
            'price',
            'is_active',
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name != 'is_active':
                field.widget.attrs.update({'class': 'form-input'})


class AdminTrackForm(forms.ModelForm):
    class Meta:
        model = Track
        fields = (
            'name',
            'slug',
            'description',
            'theme',
            'difficulty',
            'distance_goal',
            'road_color',
            'accent_color',
            'obstacle_density',
            'is_active',
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name != 'is_active':
                field.widget.attrs.update({'class': 'form-input'})
