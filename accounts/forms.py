from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User

from .models import Profile


class SignUpForm(UserCreationForm):
    email = forms.EmailField(required=True)
    full_name = forms.CharField(max_length=120, required=False)
    institution = forms.CharField(max_length=160, required=False)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ('username', 'email')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email already exists.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        # Until the email link is clicked the account cannot log in.
        user.is_active = not settings.REQUIRE_EMAIL_VERIFICATION
        if commit:
            user.save()
            profile = user.profile
            profile.full_name = self.cleaned_data.get('full_name', '')
            profile.institution = self.cleaned_data.get('institution', '')
            profile.save()
        return user


class LoginForm(AuthenticationForm):
    """Tells people with an unverified email why they cannot log in yet."""

    unverified_user = None

    def clean(self):
        username = self.cleaned_data.get('username')
        password = self.cleaned_data.get('password')
        if username and password:
            user = User.objects.filter(username=username, is_active=False).first()
            if user and user.last_login is None and user.check_password(password):
                self.unverified_user = user
                raise forms.ValidationError(
                    'Please confirm your email first. We sent a link to %(email)s.',
                    code='unverified',
                    params={'email': user.email},
                )
        return super().clean()


class ResendVerificationForm(forms.Form):
    email = forms.EmailField(widget=forms.EmailInput(attrs={'placeholder': 'you@example.com'}))


class UserEmailForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ('email',)

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if email and User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Another account already uses this email.')
        return email


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ('full_name', 'institution', 'interests', 'bio', 'avatar')
        widgets = {'bio': forms.Textarea(attrs={'rows': 4})}

    def clean_avatar(self):
        avatar = self.cleaned_data.get('avatar')
        if avatar and hasattr(avatar, 'size') and avatar.size > 2 * 1024 * 1024:
            raise forms.ValidationError('Avatar images must be 2 MB or smaller.')
        return avatar
