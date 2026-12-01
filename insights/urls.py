from django.urls import path

from . import views

urlpatterns = [
    path('dashboard/', views.dashboard, name='dashboard'),
    path('insights/similarity/', views.similarity_check, name='similarity_check'),
    path('insights/network/', views.coauthor_network, name='coauthor_network'),
]
