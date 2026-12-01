from django.urls import path

from . import views

urlpatterns = [
    path('', views.paper_list, name='paper_list'),
    path('add/', views.paper_add, name='paper_add'),
    path('export/', views.paper_export, name='paper_export'),
    path('folders/', views.folder_list, name='folder_list'),
    path('folders/<int:pk>/rename/', views.folder_rename, name='folder_rename'),
    path('folders/<int:pk>/delete/', views.folder_delete, name='folder_delete'),
    path('<int:pk>/', views.paper_detail, name='paper_detail'),
    path('<int:pk>/edit/', views.paper_edit, name='paper_edit'),
    path('<int:pk>/delete/', views.paper_delete, name='paper_delete'),
    path('<int:pk>/pdf/', views.paper_pdf, name='paper_pdf'),
    path('<int:pk>/tags/apply/', views.paper_apply_tags, name='paper_apply_tags'),
    path('<int:pk>/keywords/refresh/', views.paper_refresh_keywords, name='paper_refresh_keywords'),
    path('<int:pk>/cite/<str:style>/', views.paper_cite, name='paper_cite'),
]
