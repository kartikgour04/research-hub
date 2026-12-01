from django.contrib.auth import views as auth_views
from django.urls import include, path

from . import views
from .forms import LoginForm

EMAIL_TEMPLATES = {
    'email_template_name': 'emails/password_reset.txt',
    'html_email_template_name': 'emails/password_reset.html',
    'subject_template_name': 'emails/password_reset_subject.txt',
}

urlpatterns = [
    path('', views.home, name='home'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('search/', views.search, name='search'),
    path('signup/', views.signup, name='signup'),
    path('signup/check-email/', views.verification_sent, name='verification_sent'),
    path('signup/resend/', views.resend_verification, name='resend_verification'),
    path('verify/<uidb64>/<token>/', views.verify_email, name='verify_email'),
    path(
        'login/',
        auth_views.LoginView.as_view(redirect_authenticated_user=True, authentication_form=LoginForm),
        name='login',
    ),
    path('profile/', views.profile, name='profile'),
    path('users/<str:username>/', views.user_profile, name='user_profile'),
    path('password_reset/', auth_views.PasswordResetView.as_view(**EMAIL_TEMPLATES), name='password_reset'),
    # logout/, password_change/, the rest of password reset and friends
    path('', include('django.contrib.auth.urls')),
]
