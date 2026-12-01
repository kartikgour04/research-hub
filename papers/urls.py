from django.urls import path

from . import views

urlpatterns = [
    path('', views.paper_list, name='paper_list'),
    path('add/', views.paper_add, name='paper_add'),
    path('<int:pk>/', views.paper_detail, name='paper_detail'),
    path('<int:pk>/edit/', views.paper_edit, name='paper_edit'),
    path('<int:pk>/delete/', views.paper_delete, name='paper_delete'),
    path('<int:pk>/pdf/', views.paper_pdf, name='paper_pdf'),
]
