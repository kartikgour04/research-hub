from django.contrib.auth import views as auth_views
from django.urls import include, path

from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('search/', views.search, name='search'),
    path('signup/', views.signup, name='signup'),
    path(
        'login/',
        auth_views.LoginView.as_view(redirect_authenticated_user=True),
        name='login',
    ),
    path('profile/', views.profile, name='profile'),
    path('users/<str:username>/', views.user_profile, name='user_profile'),
    # logout/, password_change/, password_reset/ and friends
    path('', include('django.contrib.auth.urls')),
]
