from django.urls import path

from . import views

urlpatterns = [
    path('', views.discover, name='discover'),
    path('import/', views.import_arxiv, name='import_arxiv'),
]
